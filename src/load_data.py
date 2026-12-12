"""Stage 4: build the project database from the professor's files.

Creates three things in ohio_geofence_demo:
  addresses   - the five fixture records, each with a GeoJSON Point in "location"
  boundaries  - the six supplied areas, each with Polygon/MultiPolygon "geometry"
  indexes     - 2dsphere on both geometry fields, plus a normal index for the
                mailing-address text query

The 2dsphere indexes are created BEFORE inserting, so MongoDB validates every
geometry as it is stored and rejects anything it cannot index.

Run from the project root:  python src/load_data.py          (safe to repeat)
                            python src/load_data.py --reset  (drop and rebuild)
"""
import sys

from pymongo import ASCENDING, GEOSPHERE, ReplaceOne
from pymongo.errors import BulkWriteError, OperationFailure

from geofence.config import ADDRESSES, BOUNDARIES, CLASSIFICATIONS, DB_NAME, get_client, get_database
from geofence.data import boundary_documents, load_addresses
from geofence.report import Report


def create_indexes(db):
    db[ADDRESSES].create_index([("location", GEOSPHERE)], name="location_2dsphere")
    db[ADDRESSES].create_index([("mailingCity", ASCENDING), ("zip", ASCENDING)], name="mailingCity_zip")
    db[BOUNDARIES].create_index([("geometry", GEOSPHERE)], name="geometry_2dsphere")
    db[BOUNDARIES].create_index([("kind", ASCENDING)], name="kind")


def upsert_all(collection, documents):
    """Insert or replace each document by _id, so reruns never create duplicates."""
    operations = [ReplaceOne({"_id": d["_id"]}, d, upsert=True) for d in documents]
    try:
        result = collection.bulk_write(operations, ordered=False)
    except BulkWriteError as error:
        for failure in error.details.get("writeErrors", []):
            print(f"  REJECTED {failure['op'].get('_id')}: {failure['errmsg'][:300]}")
        sys.exit(f"MongoDB rejected some {collection.name} documents (see above).")
    return result.upserted_count, result.modified_count, result.matched_count


def main():
    report = Report("load_report.txt")
    client = get_client()
    db = get_database(client)

    if "--reset" in sys.argv:
        for name in (ADDRESSES, BOUNDARIES, CLASSIFICATIONS):
            db[name].drop()
        report.line(f"Dropped {ADDRESSES}, {BOUNDARIES}, {CLASSIFICATIONS} in {DB_NAME}.")

    try:
        create_indexes(db)
    except OperationFailure as error:
        sys.exit(f"Could not create indexes: {error.details.get('errmsg', error)}")

    addresses = load_addresses()
    boundaries = boundary_documents()
    report.heading(f"Loading into {DB_NAME}")
    inserted, modified, matched = upsert_all(db[ADDRESSES], addresses)
    report.line(f"{ADDRESSES}: {inserted} inserted, {modified} replaced, {matched} already present")
    inserted, modified, matched = upsert_all(db[BOUNDARIES], boundaries)
    report.line(f"{BOUNDARIES}: {inserted} inserted, {modified} replaced, {matched} already present")

    report.heading("Verification")
    ok = True
    for name, expected in ((ADDRESSES, len(addresses)), (BOUNDARIES, len(boundaries))):
        count = db[name].count_documents({})
        ok &= count == expected
        report.line(f"{name}: {count} documents (expected {expected})")
    for name in (ADDRESSES, BOUNDARIES):
        indexes = {idx["name"]: dict(idx["key"]) for idx in db[name].list_indexes()}
        report.line(f"{name} indexes: {indexes}")

    # Round-trip check: every stored geometry must equal the file's geometry exactly.
    for original in boundaries:
        stored = db[BOUNDARIES].find_one({"_id": original["_id"]})
        same = stored["geometry"] == original["geometry"]
        ok &= same
        report.line(f"  {original['_id']:11} {stored['geometry']['type']:12} stored geometry identical to file: {same}")
    for original in addresses:
        stored = db[ADDRESSES].find_one({"_id": original["_id"]})
        same = stored == original
        ok &= same
        report.line(f"  {original['_id']:15} address document identical to file: {same}")

    report.line()
    report.line("Load verified." if ok else "Load verification FAILED.")
    report.save()
    client.close()
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
