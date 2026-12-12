"""Stage 6: classify every location by mailing address AND by geography.

For each address, MongoDB is asked which stored boundaries contain its point
($geoIntersects against the indexed boundaries collection). This is a spatial
join done in application code, one indexed query per place, as in Chapter 18.
All matches are kept; nothing assumes a point belongs to exactly one area.

The rows are saved in the classifications collection, and an aggregation
pipeline (Chapter 17) summarizes them inside MongoDB.

Run from the project root:  python src/classify_locations.py
"""
import csv
import sys

from geofence.config import ADDRESSES, BOUNDARIES, CLASSIFICATIONS, RESULTS_DIR, get_client, get_database
from geofence.report import Report


def containing_boundaries(boundaries, point):
    query = {"geometry": {"$geoIntersects": {"$geometry": point}}}
    grouped = {"municipality": [], "county": [], "zcta": []}
    for match in boundaries.find(query, {"shortName": 1, "kind": 1}).sort("_id", 1):
        grouped[match["kind"]].append(match["shortName"])
    return grouped


def classify(place, grouped):
    cities = grouped["municipality"]
    return {
        "_id": place["_id"],
        "name": place["name"],
        "mailingCity": place["mailingCity"],
        "zip": place["zip"],
        "municipalities": cities,
        "municipalityLabel": ", ".join(cities) or f"Outside {place['mailingCity']} (no supplied city polygon)",
        "counties": grouped["county"],
        "zctas": grouped["zcta"],
        "insideMailingCity": place["mailingCity"] in cities,
        "zipMatchesZcta": place["zip"] in grouped["zcta"],
        "reportedJurisdiction": place.get("reportedJurisdiction"),
        "pointSource": place.get("pointSource"),
    }


SUMMARY_BY_MAILING_CITY = [
    {"$group": {
        "_id": "$mailingCity",
        "locations": {"$sum": 1},
        "insideCity": {"$sum": {"$cond": ["$insideMailingCity", 1, 0]}},
        "places": {"$push": {"name": "$name", "inside": "$insideMailingCity"}},
    }},
    {"$project": {
        "_id": 0, "mailingCity": "$_id", "locations": 1, "insideCity": 1,
        "outsideCity": {"$subtract": ["$locations", "$insideCity"]},
        "outsideNames": {"$map": {
            "input": {"$filter": {"input": "$places", "cond": {"$eq": ["$$this.inside", False]}}},
            "in": "$$this.name"}},
    }},
    {"$sort": {"mailingCity": 1}},
]

SUMMARY_BY_COUNTY = [
    {"$unwind": "$counties"},
    {"$group": {"_id": "$counties", "locations": {"$sum": 1},
                "mailingCities": {"$addToSet": "$mailingCity"},
                "zipMatchesZcta": {"$sum": {"$cond": ["$zipMatchesZcta", 1, 0]}}}},
    {"$project": {"_id": 0, "county": "$_id", "locations": 1, "mailingCities": 1, "zipMatchesZcta": 1}},
    {"$sort": {"county": 1}},
]


def main():
    report = Report("classification.txt")
    client = get_client()
    db = get_database(client)
    places = list(db[ADDRESSES].find().sort("name", 1))
    if not places or db[BOUNDARIES].count_documents({}) == 0:
        sys.exit("The collections are empty. Run python src/load_data.py first.")

    rows = [classify(place, containing_boundaries(db[BOUNDARIES], place["location"])) for place in places]
    db[CLASSIFICATIONS].delete_many({})
    db[CLASSIFICATIONS].insert_many(rows)

    report.heading("Classification: mailing address versus geography")
    header = f"{'Location':28} {'Mailing':13} {'Municipality (spatial)':34} {'County':8} {'ZCTA':6} In city?"
    report.line(header)
    report.line("-" * len(header))
    for row in rows:
        report.line(f"{row['name']:28} {row['mailingCity'] + ' ' + row['zip']:13} {row['municipalityLabel']:34} "
                    f"{', '.join(row['counties']):8} {', '.join(row['zctas']):6} "
                    f"{'yes' if row['insideMailingCity'] else 'NO'}")

    report.heading("Aggregation: by mailing city")
    for doc in db[CLASSIFICATIONS].aggregate(SUMMARY_BY_MAILING_CITY):
        report.line(f"{doc['mailingCity']}: {doc['locations']} locations, {doc['insideCity']} inside the city, "
                    f"{doc['outsideCity']} outside {doc['outsideNames']}")
    report.heading("Aggregation: by county (spatial)")
    for doc in db[CLASSIFICATIONS].aggregate(SUMMARY_BY_COUNTY):
        report.line(f"{doc['county']}: {doc['locations']} locations, mailing cities {sorted(doc['mailingCities'])}, "
                    f"postal ZIP agrees with ZCTA for {doc['zipMatchesZcta']}")
    report.save()

    RESULTS_DIR.mkdir(exist_ok=True)
    with (RESULTS_DIR / "classification.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["id", "name", "mailing_city", "zip", "municipality", "county", "zcta",
                         "inside_mailing_city", "zip_matches_zcta", "reported_jurisdiction"])
        for row in rows:
            writer.writerow([row["_id"], row["name"], row["mailingCity"], row["zip"], row["municipalityLabel"],
                             ";".join(row["counties"]), ";".join(row["zctas"]), row["insideMailingCity"],
                             row["zipMatchesZcta"], row["reportedJurisdiction"]])
    print(f"Saved results/classification.csv")
    client.close()


if __name__ == "__main__":
    main()
