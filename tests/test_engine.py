import csv
import pathlib
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "desktop"))
import engine


class EngineTests(unittest.TestCase):
    def test_complete_example_round_trip(self):
        example = pathlib.Path(__file__).resolve().parents[1] / "icore_format/icoreos-data-schema/example"
        inspection = engine.inspect({"path": str(example)})
        mapping = {}
        for entity in inspection["spec"]:
            table_name = f"data/{entity['file']}"
            table = next((item for item in inspection["tables"] if item["name"] == table_name), None)
            if table:
                mapping[entity["name"]] = {"sourceTable": table_name,
                                           "fields": {field["name"]: field["name"] for field in entity["fields"]},
                                           "constants": {}}
        with tempfile.TemporaryDirectory() as directory:
            result = engine.build({"sourcePath": str(example), "outputPath": directory,
                                   "pms": "dentrix", "practiceName": "Sample Family Dental",
                                   "packageId": "sample-round-trip", "ledgerMode": "full_history",
                                   "mapping": mapping})
            self.assertTrue(result["valid"], result["errors"])
            self.assertEqual(result["mappedTables"], 24)
            self.assertEqual(result["ledgerTotal"], "160.00")
            with zipfile.ZipFile(result["zipPath"]) as archive:
                self.assertIn("sample-round-trip/files/imaging/P1002/EX-1/BW-right.jpg", archive.namelist())

    def test_inspect_and_build_valid_package(self):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            source = root / "PatientExport.csv"
            with source.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(["PatientID", "FirstName", "LastName", "DOB", "CellPhone"])
                writer.writerow(["P-17", "Ada", "Moore", "3/9/1985", "(212) 555-0101"])
            inspection = engine.inspect({"path": str(source)})
            self.assertEqual(inspection["tables"][0]["rows"], 1)
            mapping = {"patients": {"sourceTable": source.name,
                                    "fields": {"source_id": "PatientID", "first_name": "FirstName",
                                               "last_name": "LastName", "date_of_birth": "DOB",
                                               "phone_mobile": "CellPhone"}, "constants": {}}}
            result = engine.build({"sourcePath": str(source), "outputPath": str(root),
                                   "pms": "eaglesoft", "practiceName": "Test Dental",
                                   "packageId": "test-dental-2026", "ledgerMode": "full_history",
                                   "mapping": mapping})
            self.assertTrue(result["valid"], result["errors"])
            self.assertEqual(result["ledgerTotal"], "0.00")
            self.assertTrue(pathlib.Path(result["zipPath"]).is_file())
            with zipfile.ZipFile(result["zipPath"]) as archive:
                self.assertIn("test-dental-2026/manifest.json", archive.namelist())
            with (pathlib.Path(result["packagePath"]) / "data/patients.csv").open(newline="") as handle:
                patient = next(csv.DictReader(handle))
            self.assertEqual(patient["date_of_birth"], "1985-03-09")
            self.assertEqual(patient["phone_mobile"], "2125550101")

    def test_rejects_invalid_mapping_before_creating_package(self):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            source = root / "patients.csv"
            source.write_text("ID,Name\nP1,Ada\n")
            with self.assertRaisesRegex(ValueError, "Invalid mapping"):
                engine.build({"sourcePath": str(source), "outputPath": str(root),
                              "pms": "dentrix", "practiceName": "Test",
                              "packageId": "test-package", "mapping": {
                                  "patients": {"sourceTable": source.name,
                                               "fields": {"first_name": "Missing"}}}})
            self.assertFalse((root / "test-package").exists())


if __name__ == "__main__":
    unittest.main()
