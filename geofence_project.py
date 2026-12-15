"""
Geofencing with MongoDB: Mailing Address vs. Political Boundary
Advanced Database Systems - Final Project (based on Chapter 18a)

One program file plus a data folder. It never downloads anything.

  Step 1  Read the boundary files from ./data and verify they are unchanged
  Step 2  Validate the data (structure, longitude/latitude order, closed rings)
  Step 3  Connect to MongoDB (password typed at a hidden prompt, never stored)
  Step 4  Load 10 locations + 6 boundaries, create 2dsphere indexes, verify
  Step 5  Run text queries vs. $geoWithin / $geoIntersects spatial queries
  Step 6  Classify each location and summarize with aggregation pipelines
  Step 7  Show query plans with explain()
  Step 8  Draw a map of the boundaries and locations

HOW TO RUN (VS Code on Windows)
  1. Install Python 3 and MongoDB Community Server 8.0 (runs on port 27017).
  2. In a terminal:   python -m pip install pymongo shapely matplotlib
     (shapely and matplotlib are optional; only pymongo is required)
  3. Open this file in VS Code and press the Run button (top right),
     or in a terminal:   python geofence_project.py
  4. Answer the prompts. For a default local install press Enter at each one.

DATA
  Locations: 10 SYNTHETIC points (LOCATIONS below), invented for this project.
  They are not real addresses, buildings or people. Coordinates were drawn at
  random (fixed seed) around Akron and Kent, Ohio, and each lies at least 300 m
  from every boundary edge. Each has the mailing city and ZIP an address there
  would plausibly use.
  Boundaries: six real U.S. Census Bureau TIGERweb polygons supplied with the
  course's Chapter 18a exercise (Akron and Kent city limits, Summit and Portage
  counties, ZCTAs 44312 and 44240). They live in the ./data folder next to
  this file, unchanged, and are checked against SHA-256 fingerprints of the
  original files every time the program runs.

FOLDER LAYOUT
  geofence_project.py
  data/  akron.geojson  kent.geojson  summit.geojson  portage.geojson
         zcta-44312.geojson  zcta-44240.geojson

OUTPUT
  Everything printed is also saved in ./results:
  run_report.txt, classification.csv, locations_synthetic.json, figure_boundaries_map.png

Only the database geofence_demo is ever written to.
"""
import csv
import getpass
import json
import math
import os
import sys
import hashlib
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

try:
    from pymongo import ASCENDING, GEOSPHERE, MongoClient, ReplaceOne
    from pymongo.errors import (BulkWriteError, ConfigurationError, OperationFailure,
                                ServerSelectionTimeoutError)
except ImportError:
    sys.exit("PyMongo is not installed. Run:  python -m pip install pymongo")

# --------------------------------------------------------------------------
# Settings
# --------------------------------------------------------------------------
HERE = Path(__file__).resolve().parent
RESULTS_DIR = HERE / "results"
DB_NAME = "geofence_demo"
PROTECTED_DATABASES = {"admin", "config", "local", "imdb", "pets", "pets_demo", "geospatial_demo"}


# One entry per boundary file. "short" is the plain name a mailing address would use.
BOUNDARY_FILES = [
    {"_id": "akron", "file": "akron.geojson", "kind": "municipality", "short": "Akron"},
    {"_id": "kent", "file": "kent.geojson", "kind": "municipality", "short": "Kent"},
    {"_id": "summit", "file": "summit.geojson", "kind": "county", "short": "Summit"},
    {"_id": "portage", "file": "portage.geojson", "kind": "county", "short": "Portage"},
    {"_id": "zcta-44312", "file": "zcta-44312.geojson", "kind": "zcta", "short": "44312"},
    {"_id": "zcta-44240", "file": "zcta-44240.geojson", "kind": "zcta", "short": "44240"},
]

# --------------------------------------------------------------------------
# SYNTHETIC locations (invented for this project; not real addresses or people).
# Each has the mailing city and ZIP an address there would use, plus a GeoJSON
# Point (longitude first, then latitude) for where it actually is.
# --------------------------------------------------------------------------
def site(site_id, name, city, zip_code, lon, lat):
    return {"_id": site_id, "name": name, "mailingCity": city, "state": "OH", "zip": zip_code,
            "synthetic": True, "location": {"type": "Point", "coordinates": [lon, lat]}}


LOCATIONS = [
    site("loc-01", "Location 01", "Akron", "44312", -81.438524, 41.057033),
    site("loc-02", "Location 02", "Akron", "44312", -81.434211, 41.057832),
    site("loc-03", "Location 03", "Akron", "44312", -81.429185, 41.053867),
    site("loc-04", "Location 04", "Akron", "44312", -81.403505, 41.034439),
    site("loc-05", "Location 05", "Akron", "44312", -81.419567, 41.009441),
    site("loc-06", "Location 06", "Kent", "44240", -81.369937, 41.147035),
    site("loc-07", "Location 07", "Kent", "44240", -81.362460, 41.132963),
    site("loc-08", "Location 08", "Kent", "44240", -81.358194, 41.161563),
    site("loc-09", "Location 09", "Kent", "44240", -81.360656, 41.109710),
    site("loc-10", "Location 10", "Kent", "44240", -81.304610, 41.145729),
]

AKRON_SITES = {"loc-01", "loc-02", "loc-03", "loc-04", "loc-05"}
KENT_SITES = {"loc-06", "loc-07", "loc-08", "loc-09", "loc-10"}

# Expected results, worked out independently with Shapely when the points were drawn.
EXPECTED_TEXT = {("Akron", "44312"): AKRON_SITES, ("Kent", "44240"): KENT_SITES}
EXPECTED_WITHIN = {
    "akron": {"loc-01", "loc-02", "loc-03"},
    "kent": {"loc-06", "loc-07", "loc-08"},
    "summit": AKRON_SITES,
    "portage": KENT_SITES,
    "zcta-44312": AKRON_SITES,
    "zcta-44240": KENT_SITES,
}


# --------------------------------------------------------------------------
# Output: print to the screen and keep a copy for results/run_report.txt
# --------------------------------------------------------------------------
REPORT_LINES = []


def say(text=""):
    print(text)
    REPORT_LINES.append(str(text))


def heading(text):
    say()
    say(text)
    say("-" * len(text))


def save_report():
    RESULTS_DIR.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    path = RESULTS_DIR / "run_report.txt"
    path.write_text(f"Generated {stamp}\n" + "\n".join(REPORT_LINES) + "\n", encoding="utf-8")
    print(f"\nSaved {path.relative_to(HERE)}")


# --------------------------------------------------------------------------
# Step 1: data
# --------------------------------------------------------------------------
DATA_DIR = HERE / "data"

# SHA-256 fingerprints of the original Chapter 18a boundary files. If a file
# has been edited or damaged, the program stops instead of using it.
BOUNDARY_SHA256 = {
    "akron.geojson": "acd347e9fe3dc44b66a402f9c9cfbddd4637dc746beb7dfe2f705ecce9a76755",
    "kent.geojson": "c2b35fee80db37af67c33b89e2ad45a977b84ae7993eba9b43512f6599f0f0c2",
    "summit.geojson": "15c387cbc7dc52d6340f904fd74c363ebdbededb6dfc9eaed9a2aa8432208a29",
    "portage.geojson": "8bdd33b4731c30fab66cc99b107ef5972d8e8594a9c8b0f5b4dc5bc03dd89f01",
    "zcta-44312.geojson": "609521ea03a1a3af46398297b7878471207b8d84e53a630d332cf920b48f4e34",
    "zcta-44240.geojson": "953eeb9ba4126cccd17507c6aba063488054e9276542b8a409b971ef51346e59"
}


def load_boundary_files():
    """Read the six boundary files from ./data and prove they match the originals."""
    files = {}
    for name, expected_hash in BOUNDARY_SHA256.items():
        path = DATA_DIR / name
        if not path.exists():
            sys.exit(f"Missing {path}. Put the six .geojson boundary files in a folder named "
                     f"'data' next to this program.")
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != expected_hash:
            sys.exit(f"{name} does not match the original file (SHA-256 mismatch).")
        files[name] = raw.decode("utf-8")
    return files


def boundary_documents(files):
    """Turn each one-feature GeoJSON file into one MongoDB document, geometry unchanged."""
    documents = []
    for spec in BOUNDARY_FILES:
        collection = json.loads(files[spec["file"]])
        if collection.get("type") != "FeatureCollection" or len(collection.get("features", [])) != 1:
            sys.exit(f"{spec['file']} is not a one-feature FeatureCollection.")
        feature = collection["features"][0]
        documents.append({
            "_id": spec["_id"],
            "kind": spec["kind"],
            "shortName": spec["short"],
            "name": feature.get("properties", {}).get("NAME"),
            "geoid": feature.get("properties", {}).get("GEOID"),
            "sourceFile": spec["file"],
            "source": "U.S. Census Bureau TIGERweb (supplied with Chapter 18a)",
            "geometry": feature["geometry"],
        })
    return documents


def polygons_of(geometry):
    return [geometry["coordinates"]] if geometry["type"] == "Polygon" else geometry["coordinates"]


# --------------------------------------------------------------------------
# Step 2: validation (no database needed)
# --------------------------------------------------------------------------
def meters_between(lon1, lat1, lon2, lat2):
    r = 6371008.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def validate(sites, boundaries):
    problems = 0
    heading("Step 2. Validate the supplied data")
    say(f"Synthetic locations: {len(sites)} records")
    for record in sites:
        lon, lat = record["location"]["coordinates"]
        in_ne_ohio = -82.5 <= lon <= -80.5 and 40.5 <= lat <= 41.9
        ok = record["location"]["type"] == "Point" and in_ne_ohio
        problems += 0 if ok else 1
        say(f"  {'OK ' if ok else 'BAD'} {record['_id']:15} lon={lon:.6f} lat={lat:.6f} in NE Ohio={in_ne_ohio}")
    for doc in boundaries:
        rings = [ring for polygon in polygons_of(doc["geometry"]) for ring in polygon]
        closed = all(ring[0] == ring[-1] and len(ring) >= 4 for ring in rings)
        holes = sum(len(p) - 1 for p in polygons_of(doc["geometry"]))
        problems += 0 if closed else 1
        say(f"  {'OK ' if closed else 'BAD'} {doc['sourceFile']:20} {doc['geometry']['type']:12} "
            f"parts={len(polygons_of(doc['geometry']))} holes={holes} "
            f"vertices={sum(len(r) for r in rings)} closed={closed}")

    try:
        from shapely.geometry import Point, shape
        from shapely.ops import nearest_points
        from shapely.validation import explain_validity
    except ImportError:
        say("  (Shapely not installed: independent containment check skipped)")
        return problems

    heading("Independent containment check (Shapely, not MongoDB)")
    shapes = {doc["_id"]: shape(doc["geometry"]) for doc in boundaries}
    for doc in boundaries:
        say(f"  {doc['_id']:11} Shapely says: {explain_validity(shapes[doc['_id']])}")
    for boundary_id, expected in EXPECTED_WITHIN.items():
        found = {r["_id"] for r in sites if shapes[boundary_id].contains(Point(r["location"]["coordinates"]))}
        problems += 0 if found == expected else 1
        say(f"  {'PASS' if found == expected else 'FAIL'} {boundary_id:11} {sorted(found)}")

    heading("Distance from each point to the nearest boundary edge (meters, + inside / - outside)")
    say(f"  {'location':15} {'akron':>9} {'kent':>9} {'summit':>9} {'portage':>9}")
    for record in sites:
        point = Point(record["location"]["coordinates"])
        cells = []
        for boundary_id in ["akron", "kent", "summit", "portage"]:
            geometry = shapes[boundary_id]
            nearest = nearest_points(geometry.boundary, point)[0]  # works for rings with holes
            distance = meters_between(point.x, point.y, nearest.x, nearest.y)
            cells.append(f"{(1 if geometry.contains(point) else -1) * distance:9.0f}")
        say(f"  {record['_id']:15} " + " ".join(cells))
    return problems


# --------------------------------------------------------------------------
# Step 3: connection (nothing secret is ever written to a file)
# --------------------------------------------------------------------------
def connect():
    heading("Step 3. Connect to MongoDB")
    uri = os.environ.get("MONGODB_URI")
    try:
        if uri:
            print("Using the MONGODB_URI environment variable.")
            client = MongoClient(uri, serverSelectionTimeoutMS=5000)
        else:
            print("Press Enter to accept the value in [brackets].")
            host = input("MongoDB host [127.0.0.1]: ").strip() or "127.0.0.1"
            port = int(input("MongoDB port [27017] (Chapter 16 server: 27117): ").strip() or "27017")
            user = input("Username [none]: ").strip()
            options = {}
            if user:
                options = {"username": user, "password": getpass.getpass(f"Password for {user}: "),
                           "authSource": "admin"}
            client = MongoClient(host, port, directConnection=True, serverSelectionTimeoutMS=5000, **options)
        client.admin.command("ping")
    except ServerSelectionTimeoutError:
        sys.exit("Could not reach MongoDB. On Windows, open Services and start 'MongoDB Server'.")
    except OperationFailure as error:
        sys.exit(f"MongoDB refused the login: {error.details.get('errmsg', error)}")
    except (ConfigurationError, ValueError) as error:
        sys.exit(f"Invalid connection settings: {error}")

    if DB_NAME in PROTECTED_DATABASES:
        sys.exit(f"Refusing to use database '{DB_NAME}'.")
    info = client.admin.command("buildInfo")
    users = client.admin.command("connectionStatus")["authInfo"]["authenticatedUsers"]
    say(f"Connected. MongoDB server version: {info['version']}")
    say(f"Authenticated as: {[u['user'] + '@' + u['db'] for u in users] or 'nobody (no authentication)'}")
    say(f"Project database: {DB_NAME}")
    return client


# --------------------------------------------------------------------------
# Step 4: load documents and create indexes
# --------------------------------------------------------------------------
def load(db, sites, boundaries):
    heading("Step 4. Load documents and create indexes")
    # Indexes first, so MongoDB validates every geometry as it is inserted.
    db.locations.create_index([("location", GEOSPHERE)], name="location_2dsphere")
    db.locations.create_index([("mailingCity", ASCENDING), ("zip", ASCENDING)], name="mailingCity_zip")
    db.boundaries.create_index([("geometry", GEOSPHERE)], name="geometry_2dsphere")
    db.boundaries.create_index([("kind", ASCENDING)], name="kind")

    for collection, documents in ((db.locations, sites), (db.boundaries, boundaries)):
        try:
            result = collection.bulk_write([ReplaceOne({"_id": d["_id"]}, d, upsert=True) for d in documents],
                                           ordered=False)
        except BulkWriteError as error:
            for failure in error.details.get("writeErrors", []):
                say(f"  REJECTED {failure['op'].get('_id')}: {failure['errmsg'][:300]}")
            sys.exit(f"MongoDB rejected some {collection.name} documents (see above).")
        say(f"{collection.name}: {result.upserted_count} inserted, {result.modified_count} replaced, "
            f"{result.matched_count} already present")

    ok = True
    for collection, documents in ((db.locations, sites), (db.boundaries, boundaries)):
        count = collection.count_documents({})
        ok &= count == len(documents)
        indexes = {idx["name"]: dict(idx["key"]) for idx in collection.list_indexes()}
        say(f"{collection.name}: {count} documents (expected {len(documents)}); indexes: {indexes}")
        for original in documents:
            same = collection.find_one({"_id": original["_id"]}) == original
            ok &= same
            say(f"  {original['_id']:15} stored document identical to file: {same}")
    say("Load verified." if ok else "Load verification FAILED.")
    return ok


# --------------------------------------------------------------------------
# Step 5: text queries vs. spatial queries
# --------------------------------------------------------------------------
def run_queries(db):
    heading("Step 5. Text queries vs. spatial queries")
    projection = {"_id": 1, "name": 1, "mailingCity": 1, "zip": 1}
    all_pass = True

    def show(title, query_text, documents, expected):
        found = {d["_id"] for d in documents}
        verdict = "PASS" if found == expected else "FAIL"
        say()
        say(title)
        say(f"  query: {query_text}")
        for d in documents:
            say(f"    {d['_id']:7} {d['name']:12} mailing: {d['mailingCity']} {d['zip']}")
        say(f"  -> {len(documents)} result(s); expected {sorted(expected)}: {verdict}")
        return verdict == "PASS"

    for (city, zip_code), expected in EXPECTED_TEXT.items():
        query = {"mailingCity": city, "zip": zip_code}
        docs = list(db.locations.find(query, projection).sort("_id", 1))
        all_pass &= show(f"A. Mailing address says {city} {zip_code} (text match)", json.dumps(query), docs, expected)

    titles = {"municipality": "B. Inside {} city limits", "county": "C. Inside {} County",
              "zcta": "D. Inside Census ZCTA {}"}
    for boundary_id, expected in EXPECTED_WITHIN.items():
        boundary = db.boundaries.find_one({"_id": boundary_id})
        query = {"location": {"$geoWithin": {"$geometry": boundary["geometry"]}}}
        docs = list(db.locations.find(query, projection).sort("_id", 1))
        all_pass &= show(titles[boundary["kind"]].format(boundary["shortName"]) + " ($geoWithin)",
                         f'{{"location": {{"$geoWithin": {{"$geometry": <{boundary["name"]} '
                         f'{boundary["geometry"]["type"]}>}}}}}}', docs, expected)

    say()
    say("E. Reverse lookup: which stored boundaries contain each point ($geoIntersects)")
    for place in db.locations.find({}, {"name": 1, "location": 1}).sort("_id", 1):
        matches = db.boundaries.find({"geometry": {"$geoIntersects": {"$geometry": place["location"]}}},
                                     {"name": 1, "kind": 1}).sort("kind", 1)
        say(f"    {place['_id']:7} " + (", ".join(f"{m['name']} ({m['kind']})" for m in matches)
                                          or "no supplied boundary"))
    say()
    say("All query results match the expected results." if all_pass else "Some results did NOT match the expected results.")
    return all_pass


# --------------------------------------------------------------------------
# Step 6: classification (spatial join) and aggregation
# --------------------------------------------------------------------------
SUMMARY_BY_MAILING_CITY = [
    {"$group": {"_id": "$mailingCity", "locations": {"$sum": 1},
                "insideCity": {"$sum": {"$cond": ["$insideMailingCity", 1, 0]}},
                "places": {"$push": {"name": "$name", "inside": "$insideMailingCity"}}}},
    {"$project": {"_id": 0, "mailingCity": "$_id", "locations": 1, "insideCity": 1,
                  "outsideNames": {"$map": {
                      "input": {"$filter": {"input": "$places", "cond": {"$eq": ["$$this.inside", False]}}},
                      "in": "$$this.name"}}}},
    {"$sort": {"mailingCity": 1}},
]
SUMMARY_BY_COUNTY = [
    {"$unwind": "$counties"},
    {"$group": {"_id": "$counties", "locations": {"$sum": 1}, "mailingCities": {"$addToSet": "$mailingCity"},
                "zipMatchesZcta": {"$sum": {"$cond": ["$zipMatchesZcta", 1, 0]}}}},
    {"$sort": {"_id": 1}},
]


def classify(db):
    heading("Step 6. Classify each location: mailing address vs. geography")
    rows = []
    for place in db.locations.find().sort("_id", 1):
        grouped = {"municipality": [], "county": [], "zcta": []}
        for match in db.boundaries.find({"geometry": {"$geoIntersects": {"$geometry": place["location"]}}},
                                        {"shortName": 1, "kind": 1}).sort("_id", 1):
            grouped[match["kind"]].append(match["shortName"])
        cities = grouped["municipality"]
        rows.append({
            "_id": place["_id"], "name": place["name"], "mailingCity": place["mailingCity"], "zip": place["zip"],
            "municipalities": cities,
            "municipalityLabel": ", ".join(cities) or f"Outside {place['mailingCity']}",
            "counties": grouped["county"], "zctas": grouped["zcta"],
            "insideMailingCity": place["mailingCity"] in cities,
            "zipMatchesZcta": place["zip"] in grouped["zcta"],
        })
    db.classifications.delete_many({})
    db.classifications.insert_many(rows)

    header = f"{'Location':12} {'Mailing':12} {'Municipality':15} {'County':8} {'ZCTA':6} In city?"
    say(header)
    say("-" * len(header))
    for row in rows:
        say(f"{row['name']:12} {row['mailingCity'] + ' ' + row['zip']:12} {row['municipalityLabel']:15} "
            f"{', '.join(row['counties']):8} {', '.join(row['zctas']):6} "
            f"{'yes' if row['insideMailingCity'] else 'NO'}")

    say()
    say("Aggregation: by mailing city")
    for doc in db.classifications.aggregate(SUMMARY_BY_MAILING_CITY):
        say(f"  {doc['mailingCity']}: {doc['locations']} locations, {doc['insideCity']} inside the city, "
            f"outside: {doc['outsideNames']}")
    say("Aggregation: by county (spatial)")
    for doc in db.classifications.aggregate(SUMMARY_BY_COUNTY):
        say(f"  {doc['_id']}: {doc['locations']} locations, mailing cities {sorted(doc['mailingCities'])}, "
            f"postal ZIP agrees with ZCTA for {doc['zipMatchesZcta']}")

    RESULTS_DIR.mkdir(exist_ok=True)
    with (RESULTS_DIR / "classification.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["id", "name", "mailing_city", "zip", "municipality", "county", "zcta",
                         "inside_mailing_city", "zip_matches_zcta"])
        for row in rows:
            writer.writerow([row["_id"], row["name"], row["mailingCity"], row["zip"],
                             row["municipalityLabel"], ";".join(row["counties"]), ";".join(row["zctas"]),
                             row["insideMailingCity"], row["zipMatchesZcta"]])


# --------------------------------------------------------------------------
# Step 7: query plans
# --------------------------------------------------------------------------
def stage_chain(plan):
    plan = plan.get("queryPlan", plan)
    stages = []
    while plan:
        name = plan.get("stage", "?")
        if name == "IXSCAN" and plan.get("indexName"):
            name += f"[{plan['indexName']}]"
        stages.append(name)
        plan = plan.get("inputStage") or (plan.get("inputStages") or [None])[0]
    return " > ".join(stages)


def explain_queries(db):
    heading("Step 7. Query plans (explain, executionStats)")
    akron = db.boundaries.find_one({"_id": "akron"})["geometry"]
    loc04 = db.locations.find_one({"_id": "loc-04"})["location"]
    cases = [
        ("Text query mailingCity=Akron, zip=44312", "locations", {"mailingCity": "Akron", "zip": "44312"}, None),
        ("$geoWithin Akron (2dsphere index available)", "locations",
         {"location": {"$geoWithin": {"$geometry": akron}}}, None),
        ("$geoWithin Akron (forced collection scan)", "locations",
         {"location": {"$geoWithin": {"$geometry": akron}}}, {"$natural": 1}),
        ("$geoIntersects boundaries containing loc-04", "boundaries",
         {"geometry": {"$geoIntersects": {"$geometry": loc04}}}, None),
    ]
    for title, collection, query_filter, hint in cases:
        command = {"find": collection, "filter": query_filter}
        if hint is not None:
            command["hint"] = hint
        result = db.command("explain", command, verbosity="executionStats")
        stats = result["executionStats"]
        say(title)
        say(f"  plan: {stage_chain(result['queryPlanner']['winningPlan'])}")
        say(f"  keys examined: {stats['totalKeysExamined']}, documents examined: {stats['totalDocsExamined']}, "
            f"returned: {stats['nReturned']}")


# --------------------------------------------------------------------------
# Step 8: map
# --------------------------------------------------------------------------
def draw_map(files, sites):
    heading("Step 8. Map")
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.patches import PathPatch
        from matplotlib.path import Path as MplPath
    except ImportError:
        say("Matplotlib not installed: map skipped.")
        return

    places = {p["_id"]: p for p in sites}
    panels = [
        ("Akron area (Summit County)", "summit", "akron", "zcta-44312", (-81.53, -81.37), (40.985, 41.085),
         {p: p for p in sorted(AKRON_SITES)}),
        ("Kent area (Portage County)", "portage", "kent", "zcta-44240", (-81.415, -81.285), (41.085, 41.19),
         {p: p for p in sorted(KENT_SITES)}),
    ]
    offsets = {"loc-01": (-46, 8), "loc-02": (6, 8), "loc-03": (8, -12), "loc-04": (8, 6), "loc-05": (8, 6),
               "loc-06": (8, 6), "loc-07": (8, -12), "loc-08": (8, 6), "loc-09": (8, 6), "loc-10": (-20, -16)}

    def geometry(file_id):
        spec = next(s for s in BOUNDARY_FILES if s["_id"] == file_id)
        return json.loads(files[spec["file"]])["features"][0]["geometry"]

    fig, axes = plt.subplots(1, 2, figsize=(13, 6.2))
    for ax, (title, county, city, zcta, lon_range, lat_range, labels) in zip(axes, panels):
        for polygon in polygons_of(geometry(county)):
            vertices, codes = [], []
            for ring in polygon:
                vertices += ring
                codes += [MplPath.MOVETO] + [MplPath.LINETO] * (len(ring) - 2) + [MplPath.CLOSEPOLY]
            ax.add_patch(PathPatch(MplPath(vertices, codes), facecolor="#d9efd3", edgecolor="#6aa75b",
                                   linewidth=1, label="County"))
        for file_id, label, style in ((zcta, f"ZCTA {zcta[-5:]}", {"color": "#e07b1a", "linestyle": "--"}),
                                      (city, f"{city.title()} city limits", {"color": "#1f5fbf"})):
            first = True
            for polygon in polygons_of(geometry(file_id)):
                for ring in polygon:
                    xs, ys = zip(*ring)
                    ax.plot(xs, ys, linewidth=1.5, label=label if first else None, **style)
                    first = False
        for place_id, label in labels.items():
            lon, lat = places[place_id]["location"]["coordinates"]
            ax.plot(lon, lat, "o", color="#b3122e", markersize=7, zorder=5)
            ax.annotate(label, (lon, lat), xytext=offsets[place_id], textcoords="offset points", fontsize=9,
                        zorder=6, bbox={"boxstyle": "round,pad=0.2", "fc": "white", "alpha": 0.85})
        ax.set_xlim(*lon_range)
        ax.set_ylim(*lat_range)
        ax.set_aspect(1 / math.cos(math.radians(sum(lat_range) / 2)))
        ax.set_title(title, fontsize=12)
        ax.set_xlabel("Longitude")
        ax.set_ylabel("Latitude")
        ax.legend(loc="lower left", fontsize=8, framealpha=0.9)
        ax.tick_params(labelsize=8)
    fig.suptitle("Census boundaries and 10 SYNTHETIC locations (boundaries: U.S. Census TIGERweb)",
                 fontsize=11)
    fig.tight_layout()
    RESULTS_DIR.mkdir(exist_ok=True)
    out = RESULTS_DIR / "figure_boundaries_map.png"
    fig.savefig(out, dpi=160)
    say(f"Saved {out.relative_to(HERE)}")


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------
def main():
    heading("Step 1. Read the boundary files and the synthetic locations")
    files = load_boundary_files()
    say(f"Read 6 boundary files from {DATA_DIR}; all match the original Chapter 18a files (SHA-256): "
        f"{', '.join(sorted(files))}")
    sites = LOCATIONS
    boundaries = boundary_documents(files)
    RESULTS_DIR.mkdir(exist_ok=True)
    (RESULTS_DIR / "locations_synthetic.json").write_text(json.dumps(LOCATIONS, indent=2), encoding="utf-8")
    say(f"{len(sites)} synthetic locations (saved to results/locations_synthetic.json) and "
        f"{len(boundaries)} boundaries ({dict(Counter(b['kind'] for b in boundaries))})")

    if validate(sites, boundaries):
        save_report()
        sys.exit("Data validation found problems (see above).")

    client = connect()
    db = client[DB_NAME]
    try:
        loaded = load(db, sites, boundaries)
        queries_ok = run_queries(db) if loaded else False
        if loaded:
            classify(db)
            explain_queries(db)
    finally:
        client.close()
    draw_map(files, sites)

    heading("Finished")
    say("All steps completed and every query matched the expected results." if loaded and queries_ok
        else "Finished with problems; see the messages above.")
    save_report()
    print("Outputs are in the results folder.")


if __name__ == "__main__":
    main()
