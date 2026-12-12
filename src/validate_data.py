"""Stage 3: inspect and validate the supplied data before it goes into MongoDB.

Runs without a database. It checks structure (types, closed rings, longitude
then latitude), meaning (points fall in northeast Ohio), polygon validity with
Shapely, and repeats the containment test independently of verify.py and of
MongoDB. It also measures how far each point is from each boundary line.

Run from the project root:  python src/validate_data.py
"""
import math
import sys

from shapely.geometry import Point, Polygon, shape
from shapely.validation import explain_validity

from geofence.data import BOUNDARY_FILES, EXPECTED_WITHIN, load_addresses, load_feature_collection
from geofence.report import Report

REQUIRED_FIELDS = ["_id", "name", "street", "mailingCity", "state", "zip", "location"]
# Generous box around northeast Ohio, used as a meaning check on coordinate order.
NE_OHIO = {"lon": (-82.5, -80.5), "lat": (40.5, 41.9)}


def meters_between(lon1, lat1, lon2, lat2):
    """Great-circle distance in meters (haversine, mean Earth radius)."""
    r = 6371008.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def distance_to_edge_m(point, geometry):
    """Distance in meters from a point to the nearest boundary line of a polygon."""
    nearest = geometry.boundary.interpolate(geometry.boundary.project(point))
    return meters_between(point.x, point.y, nearest.x, nearest.y)


def ring_list(geojson):
    polygons = [geojson["coordinates"]] if geojson["type"] == "Polygon" else geojson["coordinates"]
    return polygons


def main():
    report = Report("validation_report.txt")
    problems = 0
    addresses = load_addresses()

    report.heading("1. addresses.json")
    report.line(f"Records: {len(addresses)}")
    for record in addresses:
        missing = [field for field in REQUIRED_FIELDS if field not in record]
        location = record.get("location", {})
        lon, lat = location.get("coordinates", [None, None])
        in_range = -180 <= lon <= 180 and -90 <= lat <= 90
        in_ohio = NE_OHIO["lon"][0] <= lon <= NE_OHIO["lon"][1] and NE_OHIO["lat"][0] <= lat <= NE_OHIO["lat"][1]
        ok = not missing and location.get("type") == "Point" and in_range and in_ohio
        problems += 0 if ok else 1
        report.line(f"  {'OK ' if ok else 'BAD'} {record['_id']:15} {location.get('type')} "
                    f"lon={lon:.6f} lat={lat:.6f} in NE Ohio={in_ohio}"
                    + (f" missing={missing}" if missing else ""))
    report.line("  Longitude is first in every point; swapping the pair would put the points "
                "near latitude -81, which is outside the valid range.")

    report.heading("2. Boundary files")
    shapes = {}
    for spec in BOUNDARY_FILES:
        collection = load_feature_collection(spec["file"])
        feature = collection["features"][0]
        geojson = feature["geometry"]
        polygons = ring_list(geojson)
        rings = [ring for polygon in polygons for ring in polygon]
        closed = all(ring[0] == ring[-1] for ring in rings)
        long_enough = all(len(ring) >= 4 for ring in rings)
        holes = sum(len(polygon) - 1 for polygon in polygons)
        vertices = sum(len(ring) for ring in rings)
        geometry = shape(geojson)
        validity = explain_validity(geometry)
        shapes[spec["_id"]] = geometry
        ok = (collection["type"] == "FeatureCollection" and len(collection["features"]) == 1
              and closed and long_enough)
        problems += 0 if ok else 1
        report.line(f"  {'OK ' if ok else 'BAD'} {spec['file']:20} {geojson['type']:12} "
                    f"parts={len(polygons)} holes={holes} vertices={vertices} closed={closed}")
        report.line(f"      name={feature['properties'].get('NAME')!r} GEOID={feature['properties'].get('GEOID')} "
                    f"Shapely: {validity}")

    report.heading("2b. MultiPolygon parts (Kent)")
    kent = load_feature_collection("kent.geojson")["features"][0]["geometry"]
    parts = [Polygon(polygon[0], polygon[1:]) for polygon in kent["coordinates"]]
    for index, part in enumerate(parts):
        lat0 = part.centroid.y
        approx_m2 = part.area * (111320 * math.cos(math.radians(lat0))) * 110574
        report.line(f"  part {index}: {len(kent['coordinates'][index][0])} vertices, "
                    f"about {approx_m2:,.0f} square meters")
    shared = set(map(tuple, kent["coordinates"][0][0])) & set(map(tuple, kent["coordinates"][1][0]))
    report.line(f"  part 1 lies inside part 0: {parts[0].contains(parts[1])}; "
                f"shared vertices: {len(shared)}")
    inside_small = [r["_id"] for r in addresses if parts[1].contains(Point(r["location"]["coordinates"]))]
    report.line(f"  fixture points inside the small part: {inside_small or 'none'}")
    report.line("  Shapely calls this 'nested shells'. It does not affect the five points, but a point"
                " in that small area could be read as inside or outside Kent depending on whether"
                " the loop is treated as a second part or as a hole.")

    report.heading("3. Independent containment check (Shapely, not MongoDB)")
    for boundary_id, expected in EXPECTED_WITHIN.items():
        found = {r["_id"] for r in addresses if shapes[boundary_id].contains(Point(r["location"]["coordinates"]))}
        match = found == expected
        problems += 0 if match else 1
        report.line(f"  {'PASS' if match else 'FAIL'} {boundary_id:11} {sorted(found)}")

    report.heading("4. Distance from each point to the nearest edge (meters)")
    report.line("  Inside (+) or outside (-) each city and county boundary.")
    report.line(f"  {'location':15} {'akron':>9} {'kent':>9} {'summit':>9} {'portage':>9}")
    for record in addresses:
        point = Point(record["location"]["coordinates"])
        cells = []
        for boundary_id in ["akron", "kent", "summit", "portage"]:
            geometry = shapes[boundary_id]
            sign = 1 if geometry.contains(point) else -1
            cells.append(f"{sign * distance_to_edge_m(point, geometry):9.0f}")
        report.line(f"  {record['_id']:15} " + " ".join(cells))

    report.heading("Summary")
    report.line("All checks passed." if problems == 0 else f"{problems} problem(s) found.")
    report.save()
    return 0 if problems == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
