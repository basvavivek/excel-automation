import io
import unittest

import pandas as pd

from excelautomation import app, clean_table, normalize_column_names


class CleanTableTests(unittest.TestCase):
    def test_removes_duplicates_and_drops_rows_with_missing_values(self):
        source = pd.DataFrame(
            {
                "name": [" Ada ", "Ada", "Lin"],
                "score": [10, 10, None],
            }
        )

        cleaned, stats = clean_table(
            source,
            {
                "trim_whitespace": "on",
                "remove_duplicates": "on",
                "missing_strategy": "drop",
            },
        )

        self.assertEqual(cleaned.to_dict(orient="records"), [{"name": "Ada", "score": 10.0}])
        self.assertEqual(stats["duplicates_removed"], 1)
        self.assertEqual(stats["cleaned_rows"], 1)

    def test_fills_missing_numeric_and_text_values(self):
        source = pd.DataFrame(
            {
                "amount": [2.0, None, 6.0],
                "category": ["alpha", None, "alpha"],
            }
        )

        cleaned, stats = clean_table(source, {"missing_strategy": "fill"})

        self.assertEqual(cleaned["amount"].tolist(), [2.0, 4.0, 6.0])
        self.assertEqual(cleaned["category"].tolist(), ["alpha", "alpha", "alpha"])
        self.assertEqual(stats["missing_after"], 0)

    def test_normalizes_column_names_without_collisions(self):
        self.assertEqual(
            normalize_column_names(["User Name", "user-name", "!!!"]),
            ["user_name", "user_name_2", "column_3"],
        )


class UploadEndpointTests(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()

    def test_upload_returns_preview_and_downloadable_csv(self):
        response = self.client.post(
            "/api/clean",
            data={
                "file": (io.BytesIO(b"name,score\nAda,10\nAda,10\nLin,12\n"), "scores.csv"),
                "remove_duplicates": "on",
                "missing_strategy": "keep",
                "output_format": "csv",
            },
            content_type="multipart/form-data",
        )

        self.assertEqual(response.status_code, 200)
        result = response.get_json()
        self.assertEqual(result["stats"]["duplicates_removed"], 1)
        self.assertEqual(result["preview"], [{"name": "Ada", "score": 10}, {"name": "Lin", "score": 12}])

        download = self.client.get(result["download_url"])
        self.assertEqual(download.status_code, 200)
        self.assertIn(b"name,score", download.data)
        self.assertIn(b"Ada,10", download.data)
        download.close()

    def test_rejects_unsupported_file_types(self):
        response = self.client.post(
            "/api/clean",
            data={"file": (io.BytesIO(b"data"), "notes.txt")},
            content_type="multipart/form-data",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("Upload a CSV", response.get_json()["error"])

    def test_uploads_and_downloads_xlsx_workbooks(self):
        source = io.BytesIO()
        pd.DataFrame({"name": ["Ada"], "score": [10]}).to_excel(source, index=False)
        source.seek(0)

        response = self.client.post(
            "/api/clean",
            data={
                "file": (source, "scores.xlsx"),
                "missing_strategy": "keep",
                "output_format": "xlsx",
            },
            content_type="multipart/form-data",
        )

        self.assertEqual(response.status_code, 200)
        result = response.get_json()
        download = self.client.get(result["download_url"])
        cleaned = pd.read_excel(io.BytesIO(download.data))
        self.assertEqual(cleaned.to_dict(orient="records"), [{"name": "Ada", "score": 10}])
        download.close()


if __name__ == "__main__":
    unittest.main()
