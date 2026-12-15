# Mailing Address vs. Political Boundary: A Geofencing Study with MongoDB

![Python](https://img.shields.io/badge/Python-3-3776AB?logo=python&logoColor=white)
![MongoDB](https://img.shields.io/badge/MongoDB-8.0-47A248?logo=mongodb&logoColor=white)
![PyMongo](https://img.shields.io/badge/PyMongo-4.x-47A248)

Final project for **Advanced Database Systems** (Kent State University, Fall 2026), based on
*Chapter 18a: Postal Addresses and Political Boundaries*.

An address can say **"Akron, OH 44312"** even when the place is outside Akron's city limits.
This project stores ten locations and six real Census boundaries in MongoDB and shows that a
**text query on the mailing address** and a **spatial query on the boundary** give different
answers to what sounds like the same question.

![Census boundaries and the ten synthetic locations](results/figure_boundaries_map.png)

## The question

| Question | What answers it |
|---|---|
| Does the address say Akron? | The stored `mailingCity` and `zip` text |
| Is the location inside Akron? | The point and the Akron city polygon |
| Is it inside Summit County? | The same point and a different polygon |

## Data

- **Locations (synthetic):** ten made-up points, *Location 01* to *Location 10*, written in the
  code (`LOCATIONS`). They are **not real addresses, buildings or people**. Coordinates were drawn
  at random around Akron and Kent with a fixed seed, and each is at least 300 m from every boundary
  line. Locations 01-05 have the mailing address *Akron, OH 44312*; 06-10 have *Kent, OH 44240*.
- **Boundaries (real):** six U.S. Census Bureau TIGERweb polygons supplied with the course's
  Chapter 18a exercise, kept unchanged in `data/`: Akron and Kent city limits, Summit and Portage
  counties, and ZIP Code Tabulation Areas (ZCTAs) 44312 and 44240. The program checks each file
  against a SHA-256 fingerprint of the original before using it.

A ZCTA is the Census Bureau's approximation of a ZIP Code area, not an official postal boundary,
so the postal ZIP and the ZCTA are kept separate.

## Results

Run on December 14, 2026 with MongoDB 8.0.40 and Python 3.15 on Windows.
**All eight queries matched the expected results**, and an independent Shapely check agreed.

| Question | Query | Akron | Kent |
|---|---|---|---|
| Does the address say this city? | Text match on `mailingCity` + `zip` | 5 | 5 |
| Is it inside the city boundary? | `$geoWithin` city polygon | **3** | **3** |
| Is it inside the county? | `$geoWithin` county polygon | 5 | 5 |
| Is it inside the ZCTA? | `$geoWithin` ZCTA polygon | 5 | 5 |

| Location | Mailing address | Municipality (spatial) | County | ZCTA | Inside its mailing city? |
|---|---|---|---|---|---|
| Location 01-03 | Akron 44312 | Akron | Summit | 44312 | Yes |
| Location 04-05 | Akron 44312 | Outside Akron | Summit | 44312 | **No** |
| Location 06-08 | Kent 44240 | Kent | Portage | 44240 | Yes |
| Location 09-10 | Kent 44240 | Outside Kent | Portage | 44240 | **No** |

**4 of 10** mailing addresses name a city the location is not actually in, while county and ZCTA
agree with the address for all 10.

Query plans from `explain()`:

| Query | Plan | Keys examined | Docs examined | Returned |
|---|---|---|---|---|
| Text: Akron 44312 | FETCH > IXSCAN `mailingCity_zip` | 5 | 5 | 5 |
| `$geoWithin` Akron (index) | FETCH > IXSCAN `location_2dsphere` | 8 | 3 | 3 |
| `$geoWithin` Akron (forced collection scan) | COLLSCAN | 0 | 10 | 3 |
| `$geoIntersects` boundaries for Location 04 | FETCH > IXSCAN `geometry_2dsphere` | 11 | 3 | 2 |

## How it works

`geofence_project.py` runs eight steps and stops at the first problem:

1. Read the six boundary files from `data/` and verify their SHA-256 fingerprints
2. Validate the data: longitude-then-latitude order, closed rings, an independent Shapely
   containment check, and each point's distance to the nearest boundary line
3. Connect to MongoDB (the password, if any, is typed at a hidden prompt and never stored)
4. Create 2dsphere indexes **before** inserting (so MongoDB validates every geometry), load the
   documents, and check each stored document is identical to its source
5. Run text queries, `$geoWithin` queries (city, county, ZCTA) and a `$geoIntersects` reverse
   lookup, each marked PASS or FAIL
6. Classify every location (a spatial join in Python, one indexed query per location) and
   summarize with two aggregation pipelines
7. Record query plans with `explain()`
8. Draw the map

Database `geofence_demo` (the program writes nowhere else):

| Collection | Documents | Geometry | Indexes |
|---|---|---|---|
| `locations` | 10 synthetic locations | GeoJSON `Point` in `location` | `location` 2dsphere, `{mailingCity, zip}` |
| `boundaries` | 6 Census boundaries | `Polygon` / `MultiPolygon` in `geometry` | `geometry` 2dsphere, `kind` |
| `classifications` | 10 rows from step 6 | none | none |

```js
// What the address says
db.locations.find({ mailingCity: "Akron", zip: "44312" })                     // 5 results

// Where the point actually is
const akron = db.boundaries.findOne({ _id: "akron" }).geometry
db.locations.find({ location: { $geoWithin: { $geometry: akron } } })         // 3 results
```

## How to run it (Windows + VS Code)

1. Install **Python 3** and **MongoDB Community Server 8.0** (the installer runs it as a Windows
   service on port 27017).
2. Clone or download this repository and open the folder in VS Code.
3. In the terminal:

   ```
   py -m venv .venv
   .venv\Scripts\python.exe -m pip install -r requirements.txt
   .venv\Scripts\python.exe geofence_project.py
   ```

4. Press **Enter** at the three prompts for a local server with no login (or type the host, port,
   username and password of a server that has one).

Outputs are written to `results/`: `run_report.txt`, `classification.csv`,
`locations_synthetic.json` and `figure_boundaries_map.png`. Running it again is safe: documents
are replaced by `_id`, so nothing is duplicated.

## Repository structure

```
geofence_project.py   The whole program (code only)
data/                 Six Census boundary files (GeoJSON), unchanged
requirements.txt      pymongo, shapely, matplotlib
results/              Output of the run shown above
```

## Limitations

- The ten locations are synthetic and sit at least 300 m from every boundary, so the project does
  not test points right on a boundary line.
- Each location is a single point; nothing here is a legal or parcel-level determination.
- No township polygons were supplied, so the database can say "outside Akron" but not which
  township a location is in.
- Kent's boundary includes a tiny second part (about 12,000 m²) nested inside the main one; it
  affects none of the ten locations.
- With ten documents, `explain()` shows plan shape and work done, not meaningful timings.
- This run used a local MongoDB server without authentication; the program also supports a login.

## Sources

- *Advanced Database Systems* course materials, Chapters 18 and 18a:
  <https://kentcs.github.io/advanced-database/>
- U.S. Census Bureau TIGERweb (incorporated places, counties, 2020 ZCTAs) and
  [ZIP Code Tabulation Areas](https://www.census.gov/programs-surveys/geography/guidance/geo-areas/zctas.html)
- MongoDB Manual: [Geospatial queries](https://www.mongodb.com/docs/manual/geospatial-queries/),
  [GeoJSON objects](https://www.mongodb.com/docs/manual/reference/geojson/),
  [2dsphere indexes](https://www.mongodb.com/docs/manual/core/indexes/index-types/geospatial/2dsphere/),
  [$geoWithin](https://www.mongodb.com/docs/manual/reference/operator/query/geoWithin/),
  [$geoIntersects](https://www.mongodb.com/docs/manual/reference/operator/query/geoIntersects/),
  [Aggregation pipeline](https://www.mongodb.com/docs/manual/core/aggregation-pipeline/)
