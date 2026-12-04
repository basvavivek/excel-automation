# Tabulary

A small web app for cleaning tabular files. Upload a dataset, preview the cleaned rows, and download the result as an Excel workbook or CSV.

## Run locally

```powershell
python -m pip install -r requirements.txt
python excelautomation.py
```

Open <http://127.0.0.1:5000> in your browser. Uploads are limited to 25 MB.

## Supported input files

CSV, TSV, JSON, XLS, XLSX, and XLSM. The first worksheet is used for Excel workbooks.

## Cleanup options

- Trim surrounding whitespace in text cells (also treats whitespace-only cells as blank).
- Remove duplicate rows.
- Standardize column names and make duplicate headers unique.
- Drop rows with missing values, fill numeric blanks with the median and other blanks with the most common value, or leave blanks unchanged.

The app shows a preview of up to 10 cleaned rows and summary counts. Generated download files are temporary and expire after one hour if they are not downloaded.

## Run tests

```powershell
python -m unittest discover -s tests
```
