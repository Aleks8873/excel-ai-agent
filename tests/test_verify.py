"""Тесты проверяльщика отчётов и «замка» на финальном ответе (офлайн)."""

import json
import os
import shutil
import sys
import unittest
import uuid
from pathlib import Path

import openpyxl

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


def build_book(path: Path, total_ok: bool = True, bad_token: bool = False) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Data"
    ws.append(["Код", "Группа", "Кол-во"])
    ws.append(["11", "A", 10])
    ws.append(["12", "A", 20])
    ws.append(["13", "B", 5])
    w = wb.create_sheet("Итоги")
    w.append(["Метрика", "A", "B", "Итого"])
    w["B2"] = "=SUMIFS(Data!C:C,Data!B:B,B$1)"
    w["C2"] = "=SUMIFS(Data!C:C,Data!B:B,C$1)"
    w["D2"] = "=SUM(B2:C2)" if total_ok else "=B2"
    w["B3"] = '=COUNTIFS(Data!B:B,B$1,Data!C:C,">0")'
    w["C3"] = '=COUNTIFS(Data!B:B,C$1,Data!C:C,">0")'
    w["D3"] = "=SUM(B3:C3)"
    if bad_token:
        w["E1"] = "#REF!"
    wb.save(path)


def contract_for(path: Path, **over) -> dict:
    data = {
        "output": str(path),
        "metrics": {
            "sum_a": {"cell": "Итоги!B2", "expected": 30},
            "cnt_a": {"cell": "Итоги!B3", "expected": 2},
            "n_rows": {"sheet": "Data", "count_rows": True, "expected": 3},
            "n_group_a": {
                "sheet": "Data",
                "count_rows_where": {"column": "Группа", "equals": "A"},
                "expected": 2,
            },
        },
    }
    data.update(over)
    return data


class VerifyTests(unittest.TestCase):
    def test_good_report_passes(self):
        from agent.verify import verify_workbook

        tmp = make_tmp("ok")
        book = tmp / "r.xlsx"
        build_book(book)
        report = verify_workbook(contract=contract_for(book))
        self.assertTrue(report.ok, report.to_text())
        self.assertEqual(len(report.metrics), 4)

    def test_expected_mismatch_fails(self):
        from agent.verify import verify_workbook

        tmp = make_tmp("bad")
        book = tmp / "r.xlsx"
        build_book(book)
        contract = contract_for(book)
        contract["metrics"]["sum_a"]["expected"] = 31
        report = verify_workbook(contract=contract)
        self.assertFalse(report.ok)
        self.assertIn("sum_a", report.to_text())
        self.assertIn("31", report.to_text())

    def test_total_mismatch_fails(self):
        from agent.verify import verify_workbook

        tmp = make_tmp("total")
        book = tmp / "r.xlsx"
        build_book(book, total_ok=False)
        report = verify_workbook(contract=contract_for(book))
        self.assertFalse(report.ok)
        self.assertIn("«Итого»", report.to_text())

    def test_error_token_fails(self):
        from agent.verify import verify_workbook

        tmp = make_tmp("tok")
        book = tmp / "r.xlsx"
        build_book(book, bad_token=True)
        report = verify_workbook(contract=contract_for(book))
        self.assertFalse(report.ok)
        self.assertIn("#REF!", report.to_text())

    def test_missing_file_fails(self):
        from agent.verify import verify_workbook

        report = verify_workbook(path=str(make_tmp("nofile") / "none.xlsx"))
        self.assertFalse(report.ok)
        self.assertIn("не найден", report.to_text())

    def test_constant_formula_is_warning_not_failure(self):
        from agent.verify import verify_workbook

        tmp = make_tmp("const")
        book = tmp / "r.xlsx"
        build_book(book)
        wb = openpyxl.load_workbook(book)
        wb["Итоги"]["E5"] = "=0"
        wb.save(book)
        report = verify_workbook(contract=contract_for(book))
        self.assertTrue(report.ok, report.to_text())
        self.assertIn("формулы-константы", report.to_text())


class FakeProvider:
    name = "fake"
    model = "fake-1"

    def is_available(self):
        return True

    def chat(self, messages, on_token=None, **kw):
        from agent.providers.base import LLMResponse

        return LLMResponse(
            content="Thought: всё готово\nFinal Answer: отчёт готов",
            model=self.model,
            provider=self.name,
        )


class GateTests(unittest.TestCase):
    def _run(self, contract: dict, max_steps: int = 8):
        from agent.react.loop import ReActLoop

        tmp = make_tmp("gate")
        cpath = tmp / "contract.json"
        cpath.write_text(json.dumps(contract, ensure_ascii=False), encoding="utf-8")
        loop = ReActLoop(
            provider=FakeProvider(),
            tools={},
            max_steps=max_steps,
            verbose=False,
            contract=str(cpath),
        )
        return loop.run("тест")

    def test_gate_blocks_false_final(self):
        tmp = make_tmp("gatebad")
        book = tmp / "r.xlsx"
        build_book(book)
        contract = contract_for(book)
        contract["metrics"]["sum_a"]["expected"] = 999
        res = self._run(contract)
        self.assertEqual(res.stopped_reason, "verify_failed")
        self.assertIn("НЕ ПРОЙДЕНА", res.final_answer)
        self.assertFalse(res.verification_ok)

    def test_gate_allows_verified_final(self):
        tmp = make_tmp("gategood")
        book = tmp / "r.xlsx"
        build_book(book)
        res = self._run(contract_for(book))
        self.assertEqual(res.stopped_reason, "final_answer")
        self.assertTrue(res.verification_ok)
        self.assertIn("ПРОЙДЕНО", res.verification)


if __name__ == "__main__":
    unittest.main(verbosity=2)
