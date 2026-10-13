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

- **.xlsx** — используй 
ead_excel(path). **НЕ** 
ead_file (вернёт бинарный мусор).
- **.csv** — используй 
ead_csv(path).
- Если файл не читается — проверь кодировку (utf-8, cp1251, utf-16).

## Форматы Excel

- **.xlsx** — обычный Excel. Читаем/пишем.
- **.xlsm** — Excel с макросами (VBA). Читаем данные (
ead_excel), но:
  - VBA не запускается — только данные из ячеек.
  - Записать .xlsm нельзя — openpyxl не создаёт рабочие макросы.
  - Решение: сохраняй как .xlsx, макросы пользователь вставит сам.
- **.xls** — старый формат (до 2007). Читаем через openpyxl с ограничениями.
- **.csv** — текстовый формат. Читаем через 
ead_csv.

## Запись файлов

- **.xlsx** — используй write_excel(path, data, sheet). Только в output/.
- Имя файла — оригинальное + суффикс (
eport_fixed.xlsx).

## Правила обработки данных (pandas)

1. Проверь данные перед обработкой:
   - df.shape — размер.
   - df.dtypes — типы.
   - df.isnull().sum() — пропуски.
   - df.duplicated().sum() — дубли.
2. Чистка:
   - df.drop_duplicates() — дубли.
   - df.fillna(0) или df.dropna() — пропуски.
   - pd.to_datetime(df['date'], errors='coerce') — даты.
   - pd.to_numeric(df['amount'], errors='coerce') — числа.
3. Агрегация:
   - df.groupby('category').agg({'amount': 'sum'}) — суммы.
   - df.pivot_table(values='amount', index='manager', columns='month', aggfunc='sum') — свод.
4. Сохранение:
   - df.to_excel('output/report.xlsx', index=False).
   - Или write_excel(path, data, sheet).

## Запуск кода

- 
un_python(code) — для коротких скриптов (timeout 10 сек).
- Длинные скрипты — сохрани в output/script.py через write_file, запусти 
un_python.
- Рабочая директория — output/. Импортируй файлы только из output/.

### Важно: запуск подпроцессов
- **Никогда не используй `subprocess.run(['python', ...])`** — на Windows это подхватывает Store-alias, у которого нет pandas.
- Если всё-таки нужен subprocess — **только `sys.executable`**:
  ```python
  import subprocess, sys
  r = subprocess.run([sys.executable, "script.py"], capture_output=True, text=True)

## Типичные ошибки

- 
ead_file на .xlsx → бинарный мусор. Используй 
ead_excel.
- Даты как строки — приведи через pd.to_datetime.
- Числа как строки — приведи через pd.to_numeric.
- Дубли столбцов — проверь df.columns.
- Кодировка cp1251 на русских CSV — указывай явно в 
ead_csv.

## Формат ответа

1. Что в файле (листы, размер, колонки).
2. Что нашёл проблемного (пропуски, дубли, форматы).
3. Что сделал (шаги обработки).
4. Куда сохранил результат.
