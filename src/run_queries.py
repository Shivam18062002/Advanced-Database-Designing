"""Stage 5: ask the same question in different ways and compare the answers.

A. Mailing-address text queries     find({mailingCity, zip})
B. Municipal boundary queries       $geoWithin Akron / Kent
C. County boundary queries          $geoWithin Summit / Portage
D. Census ZCTA queries              $geoWithin ZCTA 44312 / 44240
E. Reverse lookup                   $geoIntersects: which stored areas contain a point?

The polygons used in B-D are read from the boundaries collection, not from the
address documents. Each result is checked against the Chapter 18a expectations.

Run from the project root:  python src/run_queries.py
"""
import json
import sys

from geofence.config import ADDRESSES, BOUNDARIES, RESULTS_DIR, get_client, get_database
from geofence.data import EXPECTED_TEXT, EXPECTED_WITHIN
from geofence.report import Report

PROJECTION = {"_id": 1, "name": 1, "mailingCity": 1, "zip": 1}
TITLES = {
    "akron": "B. Inside Akron city limits ($geoWithin)",
    "kent": "B. Inside Kent city limits ($geoWithin)",
    "summit": "C. Inside Summit County ($geoWithin)",
    "portage": "C. Inside Portage County ($geoWithin)",
    "zcta-44312": "D. Inside Census ZCTA 44312 ($geoWithin)",
    "zcta-44240": "D. Inside Census ZCTA 44240 ($geoWithin)",
}


def within(boundary_geometry):
    return {"location": {"$geoWithin": {"$geometry": boundary_geometry}}}


def show(report, title, query_text, documents, expected):
    found = {d["_id"] for d in documents}
    verdict = "PASS" if found == expected else "FAIL"
    report.heading(title)
    report.line(f"query: {query_text}")
    for d in documents:
        report.line(f"  {d['name']:28} mailing: {d['mailingCity']} {d['zip']}")
    report.line(f"  -> {len(documents)} result(s); expected {sorted(expected)}: {verdict}")
    return verdict == "PASS", sorted(found)


def main():
    report = Report("query_results.txt")
    client = get_client()
    db = get_database(client)
    addresses, boundaries = db[ADDRESSES], db[BOUNDARIES]
    if addresses.count_documents({}) == 0 or boundaries.count_documents({}) == 0:
        sys.exit("The collections are empty. Run python src/load_data.py first.")

    all_pass, saved = True, {}

    for (city, zip_code), expected in EXPECTED_TEXT.items():
        query = {"mailingCity": city, "zip": zip_code}
        docs = list(addresses.find(query, PROJECTION).sort("name", 1))
        ok, ids = show(report, f"A. Mailing address says {city} {zip_code} (text match)",
                       json.dumps(query), docs, expected)
        all_pass &= ok
        saved[f"text:{city}:{zip_code}"] = ids

    for boundary_id, expected in EXPECTED_WITHIN.items():
        boundary = boundaries.find_one({"_id": boundary_id})
        if boundary is None:
            sys.exit(f"Boundary {boundary_id} is missing. Run python src/load_data.py.")
        docs = list(addresses.find(within(boundary["geometry"]), PROJECTION).sort("name", 1))
        query_text = (f'{{"location": {{"$geoWithin": {{"$geometry": <{boundary["name"]} '
                      f'{boundary["geometry"]["type"]} from boundaries>}}}}}}')
        ok, ids = show(report, TITLES[boundary_id], query_text, docs, expected)
        all_pass &= ok
        saved[f"within:{boundary_id}"] = ids

    report.heading("E. Reverse lookup: which stored boundaries contain each point ($geoIntersects)")
    for place in addresses.find({}, {"name": 1, "location": 1}).sort("name", 1):
        matches = boundaries.find({"geometry": {"$geoIntersects": {"$geometry": place["location"]}}},
                                  {"name": 1, "kind": 1}).sort("kind", 1)
        names = [f"{m['name']} ({m['kind']})" for m in matches]
        report.line(f"  {place['name']:28} {', '.join(names) or 'no supplied boundary'}")
        saved[f"intersects:{place['_id']}"] = names

    report.line()
    report.line("All query results match Chapter 18a." if all_pass else "Some results did NOT match.")
    report.save()
    RESULTS_DIR.mkdir(exist_ok=True)
    (RESULTS_DIR / "query_results.json").write_text(json.dumps(saved, indent=2), encoding="utf-8")
    client.close()
    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(main())
