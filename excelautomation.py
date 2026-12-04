import atexit
import io
import os
import re
import shutil
import tempfile
import threading
import time
import uuid
import zipfile

import numpy as np
import pandas as pd
from flask import Flask, after_this_request, jsonify, render_template, request, send_file
from openpyxl.utils.exceptions import InvalidFileException
from werkzeug.exceptions import RequestEntityTooLarge
from werkzeug.utils import secure_filename
from xlrd.biffh import XLRDError


app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 25 * 1024 * 1024

SUPPORTED_EXTENSIONS = {".csv", ".tsv", ".xlsx", ".xls", ".xlsm", ".json"}
DOWNLOAD_TTL_SECONDS = 60 * 60
DOWNLOAD_DIRECTORY = tempfile.mkdtemp(prefix="excel-automation-")
downloads = {}
downloads_lock = threading.Lock()
atexit.register(lambda: shutil.rmtree(DOWNLOAD_DIRECTORY, ignore_errors=True))


def _delete_download(token):
    with downloads_lock:
        path = downloads.pop(token, None)
    if path:
        try:
            os.remove(path)
        except FileNotFoundError:
            pass


def _remove_expired_downloads():
    cutoff = time.time() - DOWNLOAD_TTL_SECONDS
    with downloads_lock:
        expired = [
            token
            for token, (created_at, _, _) in downloads.items()
            if created_at < cutoff
        ]
    for token in expired:
        _delete_download(token)


def read_table(filename, content):
    extension = os.path.splitext(filename)[1].lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise ValueError("Unsupported file type. Upload CSV, TSV, JSON, XLS, XLSX, or XLSM.")
    if not content:
        raise ValueError("The uploaded file is empty.")

    source = io.BytesIO(content)
    if extension == ".csv":
        return pd.read_csv(source, sep=None, engine="python", encoding="utf-8-sig")
    if extension == ".tsv":
        return pd.read_csv(source, sep="\t", encoding="utf-8-sig")
    if extension == ".json":
        return pd.read_json(source)
    return pd.read_excel(source)


def normalize_column_names(columns):
    used = set()
    normalized = []
    for position, column in enumerate(columns, start=1):
        name = re.sub(r"[^a-z0-9]+", "_", str(column).strip().lower()).strip("_")
        name = name or "column_{}".format(position)
        candidate = name
        suffix = 2
        while candidate in used:
            candidate = "{}_{}".format(name, suffix)
            suffix += 1
        used.add(candidate)
        normalized.append(candidate)
    return normalized


def clean_table(table, options):
    table = table.copy()
    original_rows, original_columns = table.shape
    duplicates_removed = 0

    if options.get("trim_whitespace"):
        for column in table.select_dtypes(include=["object", "string"]).columns:
            table[column] = table[column].map(
                lambda value: value.strip() if isinstance(value, str) else value
            )
            table[column] = table[column].replace("", np.nan)

    if options.get("normalize_columns"):
        table.columns = normalize_column_names(table.columns)

    if options.get("remove_duplicates"):
        rows_before_deduplication = len(table)
        table = table.drop_duplicates()
        duplicates_removed = rows_before_deduplication - len(table)

    missing_before = int(table.isna().sum().sum())
    missing_strategy = options.get("missing_strategy", "drop")
    if missing_strategy == "drop":
        table = table.dropna()
    elif missing_strategy == "fill":
        for column in table.columns:
            if pd.api.types.is_numeric_dtype(table[column]):
                fill_value = table[column].median()
            else:
                modes = table[column].mode(dropna=True)
                fill_value = modes.iloc[0] if not modes.empty else None
            if fill_value is not None and not pd.isna(fill_value):
                table[column] = table[column].fillna(fill_value)
    elif missing_strategy != "keep":
        raise ValueError("Choose a valid option for handling missing values.")

    missing_after = int(table.isna().sum().sum())
    return table, {
        "original_rows": int(original_rows),
        "cleaned_rows": int(table.shape[0]),
        "original_columns": int(original_columns),
        "cleaned_columns": int(table.shape[1]),
        "duplicates_removed": int(duplicates_removed),
        "missing_before": missing_before,
        "missing_after": missing_after,
    }


@app.get("/")
def index():
    return render_template("index.html")


@app.before_request
def clean_expired_downloads():
    _remove_expired_downloads()


@app.errorhandler(RequestEntityTooLarge)
def handle_large_upload(_error):
    return jsonify({"error": "The file is too large. The maximum upload size is 25 MB."}), 413


@app.post("/api/clean")
def clean_upload():
    uploaded_file = request.files.get("file")
    if uploaded_file is None or not uploaded_file.filename:
        return jsonify({"error": "Choose a file to clean."}), 400

    safe_filename = secure_filename(uploaded_file.filename)
    extension = os.path.splitext(safe_filename)[1].lower()
    if extension not in SUPPORTED_EXTENSIONS:
        return jsonify({"error": "Upload a CSV, TSV, JSON, XLS, XLSX, or XLSM file."}), 400

    try:
        table = read_table(safe_filename, uploaded_file.read())
        if table.empty and len(table.columns) == 0:
            raise ValueError("The file does not contain a tabular dataset.")
        cleaned, stats = clean_table(table, request.form)
    except (
        ValueError,
        TypeError,
        ImportError,
        UnicodeDecodeError,
        pd.errors.ParserError,
        pd.errors.EmptyDataError,
        InvalidFileException,
        XLRDError,
        zipfile.BadZipFile,
        OSError,
    ) as error:
        return jsonify({"error": str(error)}), 400

    output_format = request.form.get("output_format", "xlsx").lower()
    if output_format not in {"csv", "xlsx"}:
        return jsonify({"error": "Choose CSV or XLSX as the download format."}), 400

    token = uuid.uuid4().hex
    output_path = os.path.join(DOWNLOAD_DIRECTORY, token + "." + output_format)
    try:
        if output_format == "csv":
            cleaned.to_csv(output_path, index=False, encoding="utf-8-sig")
        else:
            cleaned.to_excel(output_path, index=False, engine="openpyxl")
    except (ValueError, TypeError, OSError, ImportError) as error:
        try:
            os.remove(output_path)
        except FileNotFoundError:
            pass
        return jsonify({"error": "Could not create the cleaned file: {}".format(error)}), 400

    with downloads_lock:
        downloads[token] = (time.time(), output_path, "{}_cleaned.{}".format(
            os.path.splitext(safe_filename)[0], output_format
        ))

    preview = cleaned.head(10).astype(object)
    preview = preview.where(pd.notna(preview), None).to_dict(orient="records")
    return jsonify(
        {
            "stats": stats,
            "columns": [str(column) for column in cleaned.columns],
            "preview": preview,
            "download_url": "/api/download/{}".format(token),
            "download_name": downloads[token][2],
        }
    )


@app.get("/api/download/<token>")
def download_cleaned_file(token):
    with downloads_lock:
        entry = downloads.get(token)
    if entry is None:
        return jsonify({"error": "This download has expired. Clean the file again."}), 404

    _, path, download_name = entry
    if not os.path.isfile(path):
        _delete_download(token)
        return jsonify({"error": "This download is no longer available. Clean the file again."}), 404

    response = send_file(
        path,
        as_attachment=True,
        download_name=download_name,
        mimetype="text/csv" if path.endswith(".csv") else
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

    @after_this_request
    def remove_download_after_response(response):
        response.call_on_close(lambda: _delete_download(token))
        return response

    return response


if __name__ == "__main__":
    app.run(debug=False)
