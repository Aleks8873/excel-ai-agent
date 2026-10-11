---

name: vba_analysis
description: Анализ VBA-макросов для Excel
triggers: [vba, макрос, macro, excel, sub, dim, range, ячейка, workbook, worksheet, .bas, ошибки, проверь, отладка, debug]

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

## Формат ответа

1. Список проблем (кратко).
2. **Полный исправленный код целиком** — обязательно в `Final Answer`.
3. Если **код не показан** — ответ **неполный**.