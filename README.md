# Ohio Geofencing and Political Boundary Classification Using MongoDB

![Python](https://img.shields.io/badge/Python-3-3776AB?logo=python&logoColor=white)
![MongoDB](https://img.shields.io/badge/MongoDB-8.0-47A248?logo=mongodb&logoColor=white)
![PyMongo](https://img.shields.io/badge/PyMongo-4.x-47A248)
![VS Code](https://img.shields.io/badge/Runs%20in-VS%20Code-007ACC?logo=visualstudiocode&logoColor=white)

Final project for **Advanced Database Systems** (Kent State University, Fall 2026), based on
*Chapter 18a: Postal Addresses and Political Boundaries*.

An address can say **"Akron, OH 44312"** without being in the City of Akron. This project stores five
public locations and six official Census boundaries in MongoDB and shows that a **text query on the
mailing address** and a **spatial query on the boundary** give different answers to what sounds like
the same question.

![Supplied boundaries and the five locations](results/figure_boundaries_map.png)

## Contents

- [The problem](#the-problem)
- [Results](#results)
- [Quick start in VS Code](#quick-start-in-vs-code)
- [How it works](#how-it-works)
- [Repository layout](#repository-layout)
- [Other ways to run it](#other-ways-to-run-it)
- [Limitations](#limitations)
- [Final paper](#final-paper)
- [Sources and acknowledgments](#sources-and-acknowledgments)

## The problem

| Question | What answers it |
|---|---|
| Does the address say Akron? | The stored `mailingCity` and `zip` text |
| Is the location inside Akron? | The point and the Akron city polygon |
| Is it inside Summit County? | The same point and a different polygon |

A ZIP Code Tabulation Area (ZCTA) is a Census approximation of ZIP coverage, not a USPS delivery
boundary, so the postal ZIP is stored separately from any spatial result.

## Results

Run on December 12, 2026 with MongoDB 8.0.40, Python 3 and PyMongo 4.20 on Windows.
All eight query checks matched Chapter 18a and two independent point-in-polygon checks.

| Location | Mailing city / ZIP | Municipality (spatial) | County | ZCTA | Inside its mailing city? |
|---|---|---|---|---|---|
| Ellet Community Center | Akron 44312 | Akron | Summit | 44312 | Yes |
| Springfield Township Hall | Akron 44312 | Outside Akron | Summit | 44312 | **No** |
| Kent City Hall | Kent 44240 | Kent | Portage | 44240 | Yes |
| Brimfield Community Center | Kent 44240 | Outside Kent | Portage | 44240 | **No** |
| Lions Community Park | Kent 44240 | Outside Kent | Portage | 44240 | **No** |

- The text query `{mailingCity: "Akron", zip: "44312"}` returns **2** locations; `$geoWithin` Akron returns **1**.
- The text query for Kent 44240 returns **3**; `$geoWithin` Kent returns **1**.
- **3 of 5** mailing cities are not the location's municipality. County and ZCTA agree with the address for all 5.

Query plans from `explain()`:

| Query | Plan | Keys examined | Docs examined | Returned |
|---|---|---|---|---|
| Text: mailingCity Akron, zip 44312 | FETCH > IXSCAN `mailingCity_zip` | 2 | 2 | 2 |
| `$geoWithin` Akron (index) | FETCH > IXSCAN `location_2dsphere` | 5 | 2 | 1 |
| `$geoWithin` Akron (forced collection scan) | COLLSCAN | 0 | 5 | 1 |
| `$geoIntersects` boundaries for Springfield Twp Hall | FETCH > IXSCAN `geometry_2dsphere` | 10 | 3 | 2 |

Full output is in [`results/`](results) and the [screenshots](docs/screenshots):

<img src="docs/screenshots/04_text_vs_city_queries.png" alt="Text query vs spatial query" width="49%"> <img src="docs/screenshots/06_classification_aggregation.png" alt="Classification table" width="49%">

## Quick start in VS Code

Full beginner instructions are in **[START_HERE.md](START_HERE.md)**.

1. Install **Python 3.12+** (tick "Add python.exe to PATH") and **MongoDB Community Server 8.0**
   (Windows installer, "Install MongoD as a Service").
2. Clone or download this repository and open the folder in VS Code (**File > Open Folder**).
3. **Terminal > Run Task > 1. Set up Python environment** (creates `.venv`, installs packages).
4. **Terminal > Run Task > 2. Check the data** (no database needed: `verify.py`, validation, tests, map).
5. **Terminal > Run Task > 3. Run the full project (MongoDB)**: pick port **27017** and leave the
   username and password empty for a default local install. Outputs are written to `results/`.

Passwords are only ever typed into VS Code's hidden prompt; nothing is stored in the code.

## How it works

Database `ohio_geofence_demo` (the scripts refuse to touch `imdb`, `admin` or other course databases):

| Collection | Documents | Geometry | Indexes |
|---|---|---|---|
| `addresses` | 5 fixture records, exactly as supplied | GeoJSON `Point` in `location` | `location` 2dsphere, `{mailingCity, zip}` |
| `boundaries` | 6 areas: Akron, Kent, Summit, Portage, ZCTA 44312, ZCTA 44240 | Full `Polygon` / `MultiPolygon` in `geometry` (Akron keeps its 13 holes) | `geometry` 2dsphere, `kind` |
| `classifications` | 5 rows written by the analysis step | none | none |

```js
// Text: what the address says
db.addresses.find({ mailingCity: "Akron", zip: "44312" })                        // 2 results

// Geometry: where the point is
const akron = db.boundaries.findOne({ _id: "akron" }).geometry
db.addresses.find({ location: { $geoWithin: { $geometry: akron } } })            // 1 result

// Reverse: which stored areas contain a point
const p = db.addresses.findOne({ _id: "springfield" }).location
db.boundaries.find({ geometry: { $geoIntersects: { $geometry: p } } })           // Summit County, ZCTA 44312
```

Pipeline (`src/run_all.py` runs it in order and stops at the first failure):

1. `validate_data.py`: structure, longitude-then-latitude order, polygon validity, an independent
   Shapely containment check, and each point's distance to the nearest boundary edge
2. `check_connection.py`: ping, server version, logged-in user
3. `load_data.py`: creates the 2dsphere indexes **before** inserting (so MongoDB validates every
   geometry), upserts the documents, then checks each stored document is identical to its file
4. `run_queries.py`: text, `$geoWithin` (city, county, ZCTA) and `$geoIntersects`, each marked PASS/FAIL
5. `classify_locations.py`: spatial join in application code plus two aggregation pipelines
6. `explain_queries.py`: query plans with and without the index
7. `make_map.py`: the map figure above

## Repository layout

```
professor_package/   Original Chapter 18a exercise files, unmodified (data, verify.py, demo.mongosh.js)
src/                 Project code (see the pipeline above); src/geofence/ holds shared helpers
tests/               Offline unit tests (no database needed)
results/             Output of the last run: text reports, CSV, map
docs/screenshots/    Terminal output from the run
scripts/             connect.sh / connect.ps1: set MONGODB_URI with a hidden password prompt
.vscode/             Run tasks, debug launchers, recommended extensions
START_HERE.md        Step-by-step guide for VS Code on Windows
requirements.txt     pymongo, shapely, matplotlib
```

## Other ways to run it

- **Chapter 16 server in the course Codespace (with authentication):** start it with
  `python server.py start`, run task **5. Create the geofenceApp login** (port 27117), then task 3 with
  username `geofenceApp`. That user can only read and write `ohio_geofence_demo`.
- **Terminal only:** set `MONGODB_URI` (`source scripts/connect.sh` in Bash or
  `. .\scripts\connect.ps1` in PowerShell), then `python src/run_all.py`.
- **MongoDB Atlas:** set `MONGODB_URI` to the Atlas connection string.

Use a real MongoDB server. Lightweight substitutes such as Mongita do not implement geospatial operators.

## Limitations

- Five representative points, not parcels or buildings. The Kent-area points are Census Geocoder
  street-range estimates and the Akron-area points are Summit County GIS address points. Nothing here
  is a legal or parcel-level determination.
- No township polygons were supplied, so the database can say "outside Akron" but not "inside
  Springfield Township"; township names come from each facility's reported jurisdiction.
- The supplied Kent `MultiPolygon` has a 9-vertex second part (about 12,000 m²) nested inside the
  first. It affects none of the five points.
- ZIP and ZCTA agree for all five points, but that does not make ZCTAs postal boundaries.
- With five documents, `explain()` shows plan shape and work counted, not meaningful timings.
- The run above used a default local MongoDB install without authentication; the code also supports
  the authenticated Chapter 16 server.

## Final paper

The technical paper is in [`paper/`](paper).

## Sources and acknowledgments

- Course materials and data: *Advanced Database Systems*, Chapters 16-18a,
  <https://kentcs.github.io/advanced-database/>. `professor_package/` is the original exercise ZIP,
  included unchanged with credit to the course.
- U.S. Census Bureau TIGERweb (incorporated places, counties, 2020 ZCTAs);
  [ZIP Code Tabulation Areas](https://www.census.gov/programs-surveys/geography/guidance/geo-areas/zctas.html);
  Census Geocoder; Summit County GIS address points.
- MongoDB Manual: [Geospatial queries](https://www.mongodb.com/docs/manual/geospatial-queries/),
  [GeoJSON objects](https://www.mongodb.com/docs/manual/reference/geojson/),
  [2dsphere indexes](https://www.mongodb.com/docs/manual/core/indexes/index-types/geospatial/2dsphere/),
  [$geoWithin](https://www.mongodb.com/docs/manual/reference/operator/query/geoWithin/),
  [$geoIntersects](https://www.mongodb.com/docs/manual/reference/operator/query/geoIntersects/),
  [Aggregation pipeline](https://www.mongodb.com/docs/manual/core/aggregation-pipeline/).
