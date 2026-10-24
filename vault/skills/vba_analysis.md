---

name: vba_analysis
description: Анализ VBA-макросов для Excel
triggers: [vba, макрос, macro, sub, dim, workbook, worksheet, .bas]

---

# Анализ VBA

## Что проверять

1. **Типы данных:**
   - `Integer` → 32767 макс → заменить на `Long`.
   - `Single` → точность → если деньги → `Double`.

2. **Обработка ошибок:**
   - `On Error Resume Next` скрывает ошибки → плохо.
   - Лучше — `On Error GoTo Handler` с `Err.Number`.
   - Всегда — проверка `Err.Number` ДО `Resume`.

3. **Работа с ячейками:**
   - `Cells()` в цикле — медленно.
   - Лучше — массив: `arr = ws.Range(...).Value`.

4. **Производительность:**
   - `Application.ScreenUpdating = False` — ускоряет.
   - `Application.Calculation = xlManual` — ускоряет.

5. **Безопасность:**
   - Не хранить пароли в коде.
   - Не использовать `Shell` без проверки.

## Инструменты

- **`.bas` (текстовый файл)** — читается через `read_file`, пишется через `write_file` в `output/`.
- **`.xlsm` / `.xlsb` / `.xlam` (VBA внутри)** — только через `read_vba` / `write_vba`. `read_file` на `.xlsm` вернёт бинарный мусор, не код.
  - `read_vba(path)` — список модулей + превью.
  - `read_vba(path, module="Module1")` — полный исходник модуля.
  - `write_vba(path, module="Module1", code="...")` — запись в `output/<имя>_out.xlsm`, исходник не трогается.
- **`write_vba`** — только редактирование **существующих** модулей (`set_module`). Новый модуль не создать. Для добавления модуля — отдельная задача.

## Формат ответа

1. Список проблем (кратко).
2. **Полный исправленный код целиком** — обязательно в `Final Answer`.
3. Если **код не показан** — ответ **неполный**.