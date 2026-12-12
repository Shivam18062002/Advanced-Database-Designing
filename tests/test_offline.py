"""Tests that need no database server.

Run from the project root:  python -m unittest discover -s tests -v
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from classify_locations import classify  # noqa: E402
from explain_queries import stage_chain  # noqa: E402
from geofence.data import BOUNDARY_FILES, boundary_documents, load_addresses  # noqa: E402


class DataFiles(unittest.TestCase):
    def test_five_fixture_records(self):
        ids = {record["_id"] for record in load_addresses()}
        self.assertEqual(ids, {"ellet", "springfield", "kent-city-hall", "brimfield", "lions"})

    def test_points_are_longitude_then_latitude(self):
        for record in load_addresses():
            lon, lat = record["location"]["coordinates"]
            self.assertTrue(-85 < lon < -80 and 38 < lat < 42, record["_id"])

    def test_boundary_documents_keep_full_geometry(self):
        documents = boundary_documents()
        self.assertEqual(len(documents), len(BOUNDARY_FILES))
        kinds = {d["_id"]: (d["kind"], d["geometry"]["type"]) for d in documents}
        self.assertEqual(kinds["kent"], ("municipality", "MultiPolygon"))
        self.assertEqual(kinds["akron"], ("municipality", "Polygon"))
        akron = next(d for d in documents if d["_id"] == "akron")
        self.assertEqual(len(akron["geometry"]["coordinates"]), 14)  # 1 exterior ring + 13 holes


class Classification(unittest.TestCase):
    place = {"_id": "springfield", "name": "Springfield Township Hall", "mailingCity": "Akron", "zip": "44312"}

    def test_outside_mailing_city(self):
        row = classify(self.place, {"municipality": [], "county": ["Summit"], "zcta": ["44312"]})
        self.assertFalse(row["insideMailingCity"])
        self.assertTrue(row["zipMatchesZcta"])
        self.assertIn("Outside Akron", row["municipalityLabel"])

    def test_inside_mailing_city(self):
        row = classify(self.place, {"municipality": ["Akron"], "county": ["Summit"], "zcta": ["44312"]})
        self.assertTrue(row["insideMailingCity"])


class ExplainParsing(unittest.TestCase):
    def test_classic_plan(self):
        plan = {"stage": "FETCH", "inputStage": {"stage": "IXSCAN", "indexName": "location_2dsphere"}}
        self.assertEqual(stage_chain(plan), "FETCH > IXSCAN[location_2dsphere]")

    def test_slot_based_plan_wrapper(self):
        self.assertEqual(stage_chain({"queryPlan": {"stage": "COLLSCAN"}}), "COLLSCAN")


if __name__ == "__main__":
    unittest.main()
