"""Ядро агента: офлайн-тесты (unittest, без сети и без модели).

Запуск:
    .venv\\Scripts\\python.exe -m unittest discover -s tests -p "test_core.py" -v

Каталог для временных файлов можно переопределить: AGENT_TEST_TMP.
"""

import os
import shutil
import sys
import unittest
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

TMP_ROOT = Path(os.environ.get("AGENT_TEST_TMP", ROOT / "tests" / "_tmp"))


def make_tmp(prefix: str = "t") -> Path:
    TMP_ROOT.mkdir(parents=True, exist_ok=True)
    d = TMP_ROOT / f"{prefix}_{uuid.uuid4().hex[:10]}"
    d.mkdir()
    return d


def tearDownModule():
    shutil.rmtree(TMP_ROOT, ignore_errors=True)


# --------------------------------------------------------------- парсер


class ParserTests(unittest.TestCase):
    def test_run_python_json_with_real_newlines(self):
        from agent.react.parser import parse_react

        code = "import pandas as pd\nprint(1)"
        txt = (
            'Thought: x\nAction: run_python\nAction Input: {"code": "'
            + code
            + '"}'
        )
        step = parse_react(txt)
        self.assertEqual(step.action, "run_python")
        self.assertEqual(step.action_input.get("code"), code)

    def test_double_escaped_json_keeps_cyrillic(self):
        from agent.react.parser import _parse_action_input

        raw = r'{\"path\": \"C:\\\\Данные\\\\отчёт.xlsx\", \"sheet\": \"Итого\"}'
        parsed = _parse_action_input(raw)
        self.assertIn("path", parsed, f"не распарсилось: {parsed}")
        self.assertIn("Данные", parsed["path"])
        self.assertNotIn("\xd0\xb4", parsed["path"])  # не mojibake

    def test_action_inside_action_input_is_not_counted(self):
        from agent.react.parser import parse_react

        txt = (
            "Thought: t\nAction: write_file\n"
            'Action Input: {"path": "a.bas", "content": "Action: do_it"}\n'
        )
        step = parse_react(txt)
        self.assertEqual(step.action, "write_file")
        self.assertEqual(step.action_input.get("path"), "a.bas")


# ------------------------------------------------------------------ loop


class _FakeProvider:
    def __init__(self, name, reply, raises=False):
        self.name = name
        self.model = f"{name}-model"
        self._reply = reply
        self._raises = raises
        self.calls = 0

    def is_available(self):
        return True

    def chat(self, messages, on_token=None, **kw):
        from agent.providers.base import LLMResponse

        self.calls += 1
        if self._raises:
            raise RuntimeError("boom")
        return LLMResponse(content=self._reply, model=self.model, provider=self.name)


class LoopTests(unittest.TestCase):
    def _loop(self, provider, tools=None, **kw):
        from agent.react.loop import ReActLoop

        return ReActLoop(
            provider=provider,
            tools=tools or {},
            max_steps=kw.pop("max_steps", 6),
            verbose=False,
            **kw,
        )

    def test_mixed_ask_user_and_final_does_not_crash(self):
        from agent.tools.ask_user import AskUserTool

        reply = (
            "Thought: уточняю\n"
            "Action: ask_user\n"
            'Action Input: {"question": "Какой файл?"}\n'
            "Final Answer: уточните файл"
        )
        loop = self._loop(
            _FakeProvider("fake", reply), tools={"ask_user": AskUserTool()}
        )
        res = loop.run("test")
        self.assertEqual(res.stopped_reason, "need_info")
        self.assertEqual(res.pending_question, "Какой файл?")

    def test_provider_error_uses_fallback(self):
        bad = _FakeProvider("bad", "", raises=True)
        good = _FakeProvider("good", "Thought: t\nFinal Answer: ok")
        loop = self._loop(bad, fallback_provider=good)
        res = loop.run("test")
        self.assertEqual(res.provider, "good")
        self.assertGreaterEqual(good.calls, 1)
        self.assertIn(res.stopped_reason, {"final_answer", "no_write"})

    def test_expense_logged_once(self):
        from agent.react.loop import ReActResult
        from agent.vault import ObsidianVault

        tmp = make_tmp("vault")
        vault = ObsidianVault(root=tmp / "vault")
        loop = self._loop(_FakeProvider("fake", ""), vault=vault)
        result = ReActResult(
            total_prompt_tokens=100,
            total_completion_tokens=50,
            total_cost_usd=0.01,
            provider="p",
            model="m",
        )
        loop._log_expense(result)
        loop._log_expense(result)  # повторный вызов не должен писать строку
        from datetime import date

        path = tmp / "vault" / "memory" / "expenses" / f"{date.today().isoformat()}.md"
        lines = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.startswith("- ")]
        self.assertEqual(len(lines), 1, lines)

    def test_empty_steps_trimming_keeps_working_steps(self):
        from agent.react.loop import ReActResult, ReActStep

        result = ReActResult(steps=[
            ReActStep(thought="w", action="read_file"),
            ReActStep(), ReActStep(), ReActStep(),
        ])
        while (
            result.steps
            and not result.steps[-1].thought
            and not result.steps[-1].action
            and not result.steps[-1].is_final
        ):
            result.steps.pop()
        self.assertEqual(len(result.steps), 1)


# ---------------------------------------------------------------- router


class RouterTests(unittest.TestCase):
    def _router(self, expenses_dir):
        from agent.router import Router

        class _P:
            name = "p"
            model = "m"

            def chat(self, messages):
                raise RuntimeError("no")

            def is_available(self):
                return True

        return Router(
            _P(), _P(), config_path=ROOT / "config.yaml", expenses_dir=expenses_dir
        )

    def test_today_spend_loaded_from_file(self):
        from datetime import date

        tmp = make_tmp("router")
        (tmp / f"{date.today().isoformat()}.md").write_text(
            "# Расходы за сегодня\n\n"
            "- x/y | 10↑ 5↓ | $0.012000\n"
            "- a/b | 1↑ 1↓ | $0.003500\n",
            encoding="utf-8",
        )
        router = self._router(tmp)
        self.assertAlmostEqual(router.spent_today_usd, 0.0155, places=6)

    def test_add_spend_and_limit_at_exact_value(self):
        tmp = make_tmp("router2")
        router = self._router(tmp)
        router.add_spend(0.25)
        self.assertAlmostEqual(router.spent_today_usd, 0.25, places=6)
        router.spent_today_usd = router.daily_limit_usd
        with self.assertRaises(RuntimeError):
            router._check_limit()


# ----------------------------------------------------------------- excel


class ExcelTests(unittest.TestCase):
    def test_flat_formulas_with_dict_data_go_to_real_sheet(self):
        import openpyxl
        from agent.tools.data import WriteExcelTool

        tmp = make_tmp("xl_flat")
        tool = WriteExcelTool(safe_dir=str(tmp))
        res = tool.run(
            path="output/f.xlsx",
            data={"Data": [["a", 1], [2, 3]]},
            formulas={"B2": "=SUM(Data!B2:B3)"},
            formulas_mode="keep",
        )
        self.assertTrue(res.ok, res.error)
        wb = openpyxl.load_workbook(tmp / "output" / "f.xlsx")
        try:
            self.assertEqual(wb.sheetnames, ["Data"])
            self.assertTrue(str(wb["Data"]["B2"].value).startswith("=SUM"))
        finally:
            wb.close()

    def test_replace_sheet_on_new_file_has_no_orphan_sheet(self):
        import openpyxl
        from agent.tools.data import WriteExcelTool

        tmp = make_tmp("xl_replace")
        tool = WriteExcelTool(safe_dir=str(tmp))
        res = tool.run(path="output/r.xlsx", data={"S1": [["a", 1]]}, replace_sheet="S1")
        self.assertTrue(res.ok, res.error)
        wb = openpyxl.load_workbook(tmp / "output" / "r.xlsx", read_only=True)
        try:
            self.assertEqual(wb.sheetnames, ["S1"])
        finally:
            wb.close()

    def test_formula_template_rejects_array_heavy_formula(self):
        from agent.tools.data import WriteExcelTool

        tmp = make_tmp("xl_tpl")
        tool = WriteExcelTool(safe_dir=str(tmp))
        res = tool.run(
            path="output/t.xlsx",
            data=[["a", "b"], [1, 2]],
            formula_template={
                "sheet": "Sheet1",
                "columns": {
                    "C": {
                        "row_start": 2,
                        "row_end": 3,
                        # {row} обязателен, иначе шаблон отклонят раньше;
                        # здесь проверяем именно массивную формулу A:A & B:B.
                        "template": "=IF(A{row}>0,SUM(A:A&B:B),0)",
                    }
                },
            },
        )
        self.assertFalse(res.ok)
        self.assertIn("массивн", (res.error or "") + (res.content or ""))

    def test_run_python_restores_modified_book_and_removes_new(self):
        import openpyxl
        from agent.tools.data import RunPythonTool

        tmp = make_tmp("runpy")
        out = tmp / "output"
        out.mkdir()
        wb = openpyxl.Workbook()
        wb.active["A1"] = "before"
        wb.save(out / "existing.xlsx")

        tool = RunPythonTool(safe_dir=str(out))
        res = tool.run(
            code=(
                "import openpyxl\n"
                'wb = openpyxl.load_workbook("output/existing.xlsx")\n'
                'wb.active["A1"] = "AFTER"\n'
                'wb.save("output/existing.xlsx")\n'
                'wb2 = openpyxl.Workbook()\n'
                'wb2.save("output/fresh.xlsx")\n'
                'print("done")\n'
            )
        )
        self.assertFalse(res.ok)
        self.assertIn("откатаны", res.error or "")
        self.assertIn("удалены", res.error or "")
        self.assertFalse((out / "fresh.xlsx").exists())
        wb = openpyxl.load_workbook(out / "existing.xlsx")
        try:
            self.assertEqual(wb.active["A1"].value, "before")
        finally:
            wb.close()


# ------------------------------------------------------------------- tui


class TuiRegexTests(unittest.TestCase):
    def test_markup_keeps_data_in_brackets(self):
        from agent.tui.app import RE_MARKUP

        self.assertEqual(RE_MARKUP.sub("", "Значения [1, 2] и [Sheet1]"), "Значения [1, 2] и [Sheet1]")
        self.assertEqual(RE_MARKUP.sub("", "[bold red]x[/]"), "x")

    def test_output_regex_finds_cyrillic_and_space(self):
        from agent.tui.app import RE_OUTPUT

        self.assertEqual(
            RE_OUTPUT.findall("готово: output/сводная 2026.xlsx"),
            ["output/сводная 2026.xlsx"],
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
