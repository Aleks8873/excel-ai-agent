---
name: excel_processing
description: Правила работы с Excel и CSV на Python (pandas, openpyxl)
triggers:
  - excel
  - xlsx
  - xlsm
  - csv
  - таблица
  - свод
  - отчёт
  - данные
  - pandas
  - openpyxl
---

# Работа с Excel и CSV

## Чтение файлов

- **.xlsx** — используй `read_excel(path)`. НЕ `read_file` (вернёт бинарный мусор).
- **.csv** — используй `read_csv(path)`.
- Если файл не читается — проверь кодировку (utf-8, cp1251, utf-16).

## Форматы Excel

- **.xlsx** — обычный Excel. Читаем/пишем.
- **.xlsm** — Excel с макросами (VBA). Читаем данные (`read_excel`), но:
  - VBA не запускается — только данные из ячеек.
  - Записать .xlsm нельзя — openpyxl не создаёт рабочие макросы.
  - Решение: сохраняй как .xlsx, макросы пользователь вставит сам.
- **.xls** — старый формат (до 2007). Читаем через openpyxl с ограничениями.
- **.csv** — текстовый формат. Читаем через `read_csv`.

## Запись файлов

- **.xlsx, простой однолистовой** — `write_excel(path, data, sheet)`. Только в `output/`.
- **.xlsx, красивый многолистовой с pivot + chart** — `create_report(...)`. См. ниже.
- **.csv** — промежуточный формат для передачи данных между шагами. Пиши через `run_python` (`df.to_csv('output/clean.csv', index=False, encoding='utf-8')`).
- НЕ используй `pd.ExcelWriter` напрямую в `run_python` — это обходит инструменты и даёт «голый» отчёт без форматирования.
- Имя файла — оригинальное + суффикс (`report_fixed.xlsx`).

## Пайплайн отчёта (ОБЯЗАТЕЛЬНО)

Финальный отчёт клиенту — **всегда через `create_report`** (Dumont).

**Порядок:**
1. `read_excel` / `read_csv` — читаем сырьё.
2. `run_python` — pandas: чистка, объединение, агрегация.
3. **Обязательно:** `df.to_csv('output/clean.csv', index=False, encoding='utf-8')` — промежуточный результат.
4. `create_report(csv_path='clean.csv', xlsx_path='report.xlsx', pivot_values='Сумма', pivot_index='Категория', pivot_columns='Город', aggfunc='sum', chart='bar')` — финальный отчёт.

**Что даёт `create_report`:**
- Лист **Data** — сырые данные с автофильтрами и форматированием.
- Лист **Pivot** — сводная с итогами (Totals по строкам и колонкам).
- Лист **Charts** — встроенный график.
- Всё в одном `.xlsx`.

**Параметры `create_report`:**
- `csv_path` (обязательно) — путь к CSV в `output/`.
- `xlsx_path` (обязательно) — имя итогового файла в `output/`.
- `pivot_values` (обязательно) — колонка-значение для агрегации.
- `pivot_index` (обязательно) — колонка-строки.
- `pivot_columns` (опционально) — колонка-колонки. Если не задана — Dumont подставит колонку-заглушку «Итого».
- `aggfunc` — `sum`/`mean`/`count`/`min`/`max` (по умолчанию `sum`).
- `chart` — `bar`/`line`/`pie`/`doughnut`/`scatter`/`area`/`none` (по умолчанию `bar`).

**ВАЖНО:** `create_report` НЕ чистит данные. Если категории в разном регистре, пропуски, дубли — они попадут в отчёт как есть. **Сначала чисти, потом `create_report`.**

**Когда `create_report` не подходит:**
- Нужна только **одна таблица** без pivot и графика → `write_excel`.
- Клиент просит **несколько отдельных листов** без pivot → `write_excel` несколько раз.
## Обязательная очистка (НЕ ПРОПУСКАТЬ)

**Перед любым groupby / pivot_table / create_report — обязательно:**

1. `df[col] = df[col].astype(str).str.strip()` — для `Менеджер`, `Категория`, `Город`, `Manager`, `Category`, `Region`.
2. `df[col] = df[col].str.lower().str.strip()` — для категорий (единый регистр).
3. `df = df.drop_duplicates()` — дубли.
4. `pd.to_numeric(df["Сумма"], errors="coerce")` — числа.
5. `pd.to_datetime(df["Дата"], errors="coerce", dayfirst=True)` — даты (русский формат).
6. `df = df.dropna(subset=["Менеджер", "Сумма"])` — пропуски в ключевых.

**Проверка:** `df['Менеджер'].nunique()` до и после. Если было `'  Иванов  '` и `'Иванов'` — после strip их станет **1**, а не 2.

**Без этой очистки отчёт НЕВАЛИДЕН.** `create_report` не чистит — только форматирует.

## Похожие фамилии — НЕ объединять

`Иванов` / `Иванова`, `Сидоров` / `Сидорова`, `Петров` / `Петрова` — **разные люди**, если в данных нет подтверждения (email, табельный номер, явная пометка «один и тот же»).

Запрещено:
- fuzzy-matching по фамилиям;
- `str.lower()` / `str.title()` для «склейки» фамилий;
- ручное объединение «на глаз».

Разрешено:
- `strip()`, `drop_duplicates()` — техническая очистка от пробелов и полных дублей.

Если сомневаешься — оставь как есть и напиши в Final Answer: «в данных есть похожие фамилии X/Y, объединение не выполнялось».

## Большие данные (> 30 строк)

read_excel возвращает ТОЛЬКО превью (до max_rows). Если данных больше 30 строк — НЕ пытайся прочитать всё через read_excel (не выйдет).

Правильно:
1. run_python: df = pd.read_excel('sales_q1.xlsx', sheet_name='Q1') — читает всё.
2. Очистка в том же run_python: strip, drop_duplicates, to_numeric, dropna.
3. Промежуточный CSV: df.to_csv('output/clean.csv', index=False).
4. write_excel — только для АГРЕГАТОВ (5–15 строк: сводка по менеджерам). Сырьё (100+ строк) в write_excel НЕ передавай — раздует контекст и сломает парсер.

Пример агрегата для write_excel:
    pivot = df.groupby('Менеджер', as_index=False)['Сумма'].sum()
    print(pivot.to_dict('records'))  # 5-10 строк — вот это в write_excel


---

## Правила обработки данных (pandas)

1. Проверь данные перед обработкой:
   - `df.shape` — размер.
   - `df.dtypes` — типы.
   - `df.isnull().sum()` — пропуски.
   - `df.duplicated().sum()` — дубли.
2. Чистка:
   - `df.drop_duplicates()` — дубли.
   - `df.fillna(0)` или `df.dropna()` — пропуски.
   - `pd.to_datetime(df['date'], errors='coerce')` — даты.
   - `pd.to_numeric(df['amount'], errors='coerce')` — числа.
3. Агрегация:
   - `df.groupby('category').agg({'amount': 'sum'})` — суммы.
   - `df.pivot_table(values='amount', index='manager', columns='month', aggfunc='sum')` — свод.
4. Сохранение:
   - `df.to_excel('output/report.xlsx', index=False)` — только если НЕ подходит `create_report`.
   - Или `write_excel(path, data, sheet)`.

## Запуск кода

- `run_python(code)` — для коротких скриптов (timeout 10 сек).
- Длинные скрипты — сохрани в `output/script.py` через `write_file`, запусти `run_python`.
- Рабочая директория — **корень проекта** (`D:\Агент`). Входные файлы (`sales_q1.xlsx`) — по имени. Результаты — в `output/` явно.
- НЕ используй `pd.ExcelWriter` напрямую — для отчёта клиенту есть `create_report`.

## Типичные ошибки

- `read_file` на `.xlsx` → бинарный мусор. Используй `read_excel`.
- Даты как строки — приведи через `pd.to_datetime`.
- Числа как строки — приведи через `pd.to_numeric`.
- Дубли столбцов — проверь `df.columns`.
- Кодировка `cp1251` на русских CSV — указывай явно в `read_csv`.
- `create_report` не работает без pandas — проверь, что pandas установлен.

## Формат ответа

1. Что в файле (листы, размер, колонки).
2. Что нашёл проблемного (пропуски, дубли, форматы).
3. Что сделал (шаги обработки).
4. Куда сохранил результат.

---

## Формулы в отчётах (P1)

Если клиент просит «формулы», «пересчёт», «динамический отчёт» — итоговые ячейки должны быть **формулами**, а не статичными числами.

**Использование:**
```python
write_excel(path="report_formulas.xlsx", data=[...], sheet="Pivot", formulas={"B4": "=SUM(B2:B3)"}, formulas_mode="keep")
```

**Параметры:**
- `formulas` (dict) — `{"B4": "=SUM(B2:B3)"}`.
- `formulas_mode`: `"keep"` — формулы как есть, Excel пересчитает; `"values"` (по умолчанию) — пересчёт и замена на числа.

**Когда НЕ использовать:** одна таблица без итогов → обычный `write_excel`; pivot+chart → `create_report` (формулы не поддерживает).

---
