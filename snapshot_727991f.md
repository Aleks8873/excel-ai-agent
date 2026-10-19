# Снимок проекта AI-агент (для нового чата)

**Дата:** 2026-10-19 (вечер)
**Машина:** Ноут (D:\Агент) — основной, Стационар (C:\Агент) — синхронизация через bundle
**Git:** HEAD = `727991f`, working tree clean
**Remote:** не настроен, перенос через git bundle
**Карта:** PROJECT_MAP.md актуальна до `ab29396`, сегодняшние фиксы не отражены — поправить.

## Правила работы
(без изменений — см. PROJECT_MAP.md, раздел «Принципы работы»)

## Сделано в сессии 2026-10-19 (вечер) — фиксы багов

**Парсер (`agent/react/parser.py`):**
- Убран мёртвый `MODEL RAW:` — резал валидный JSON с переносами.
- JSON-ветка срабатывает и при префиксе (`Thought: ...\n\n{...}`): условие `"{" in stripped` + fallback `stripped[stripped.find("{"):]`.
- Тест 4/4: чистый JSON, JSON с префиксом, текстовый, JSON с переносами — все `read_excel`.
- История: `c0cfc28` (фикс) → `6fbb9cb` (revert, ошибочно) → `727991f` (правильный фикс).

**`WriteExcelTool` (`agent/tools/data.py`):**
- Проверка **до записи**: если формулы ссылаются на лист, которого нет в `data` (например, `Pivot` на `Data`, а `Data` не передан) — `ToolResult(ok=False, error="формулы ссылаются на лист(ы) ['data']...")`, файл не создаётся. Коммит `9db1f30`.
- `append=True`: **не удаляет** существующий лист (`wb.remove` убран), дописывает строки в конец. Пропускает дубль заголовка, если первая строка `rows` совпадает с `ws[1]`. Коммит `bbfbc5c`.

**`ReadCsvTool`:**
- `delimiter` теперь используется: разбивка по разделителю для отображения (`" | ".join(parts)`).
- Автоопределение разделителя (`;`, `\t`, `|`), если `delimiter` не задан явно. Коммит `bbfbc5c`.

**Правило «не терять строки» (коммит `6f23cd9`):**
- В `REACT_SYSTEM_PROMPT` и `vault/skills/excel_processing.md`: `drop_duplicates()` только по всем полям, `dropna()` только без ключевых, контроль `len(df)` до/после.

## Проверено фактами

| Что | Результат |
|---|---|
| Парсер 4 случая | 4/4 `read_excel` |
| `append` (Data + дописать) | 4 строки, заголовок один |
| `read_csv` с `;` | разделитель `';'`, `a | b | c` |
| Super `formulas_real` после фикса Data | **5/5**, 15 шагов, 555s, `Pivot!F6=3 905 785` |

## Открытые баги (на следующую сессию)

1. **`model_broken` у Super free** — reasoning съедает `max_tokens`, `content: null` при `finish_reason: stop`. `OpenRouterProvider` не различает «модель подумала, но не ответила» и «сломалась». Нужна диагностика `reasoning_details` + `finish_reason` при пустом `content`. Это **не парсер** и не VPN.
2. **`max_tokens` не задан в `OpenRouterProvider`** — для reasoning-моделей риск (Lightning сожгла бюджет). Добавить явный лимит (16k+ для reasoning).
3. **`_file_exists` ложный положительный (1.3)** — старый файл в `output/` от прошлого прогона + `min_mtime` не передан → агент примет `Final Answer` без создания файла. В `main.py` защиты нет.
4. **`main.py` парсер флагов (1.4)** — `/agent --cloud-good --apply задача`: `--apply` игнорируется (парсится только первым). Заменить на `while tokens`.
5. **`WriteExcelTool._apply_formulas`** — при отсутствии листа `formulas` возвращает `#REF!`, но `_apply_formulas` это проглатывает (в `no_formula_errors` чисто, `Pivot!F6=0.0`). Проверка в `run()` теперь ловит **до** записи, но `_apply_formulas` всё ещё не проверяет.

## Не сделано / отложено

- Регресс парсера: Super упал в `model_broken` (free-пул, reasoning) — не показатель. Перепрогнать при стабильном пуле или на платной.
- `REACT_SYSTEM_PROMPT` — вынос Excel в скилл (высокий риск регрессии, отдельный эксперимент).
- `data.py` разбить на файлы (когда будет следующая фича в Excel).
- `_log_expense` разнести по папкам (изменение vault-структуры).
- `pricing` в `config.yaml` устарел (OpenRouter возвращает `cost_usd`).

## План на следующую сессию (приоритет)

1. **`OpenRouterProvider` — диагностика `content: null`**: при пустом `content` логировать `finish_reason`, `len(reasoning_details)`. Не подставлять reasoning в ответ (P0.2.2 ломал Super).
2. **`max_tokens`** — явный лимит для reasoning-моделей.
3. **`_file_exists` (1.3)** — `min_mtime` для существующих файлов.
4. **`main.py` флаги (1.4)** — `while tokens`, порядок любой.
5. Регресс: Super на `formulas_real` и `live` при стабильном free-пуле.

## Команды для снимка

git --no-pager log --oneline -10
git status
python -c "print(open('PROJECT_MAP.md', encoding='utf-8').read())"
