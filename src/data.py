"""Read the professor's data files without changing them."""
import json

from .config import DATA_DIR

# One entry per supplied boundary file. "short" is the plain place name that a
# mailing city would use, so "Akron city" can be compared with mailingCity "Akron".
BOUNDARY_FILES = [
    {"_id": "akron", "file": "akron.geojson", "kind": "municipality", "short": "Akron"},
    {"_id": "kent", "file": "kent.geojson", "kind": "municipality", "short": "Kent"},
    {"_id": "summit", "file": "summit.geojson", "kind": "county", "short": "Summit"},
    {"_id": "portage", "file": "portage.geojson", "kind": "county", "short": "Portage"},
    {"_id": "zcta-44312", "file": "zcta-44312.geojson", "kind": "zcta", "short": "44312"},
    {"_id": "zcta-44240", "file": "zcta-44240.geojson", "kind": "zcta", "short": "44240"},
]

# Expected memberships, taken from Chapter 18a and the supplied verify.py.
EXPECTED_WITHIN = {
    "akron": {"ellet"},
    "kent": {"kent-city-hall"},
    "summit": {"ellet", "springfield"},
    "portage": {"kent-city-hall", "brimfield", "lions"},
    "zcta-44312": {"ellet", "springfield"},
    "zcta-44240": {"kent-city-hall", "brimfield", "lions"},
}
EXPECTED_TEXT = {
    ("Akron", "44312"): {"ellet", "springfield"},
    ("Kent", "44240"): {"kent-city-hall", "brimfield", "lions"},
}


def load_addresses():
    """Return the five fixture records exactly as supplied."""
    with (DATA_DIR / "addresses.json").open(encoding="utf-8") as stream:
        return json.load(stream)


def load_feature_collection(file_name):
    with (DATA_DIR / file_name).open(encoding="utf-8") as stream:
        return json.load(stream)


def boundary_documents():
    """Turn each one-feature FeatureCollection into one MongoDB document.

    The geometry is copied as-is (Polygon or MultiPolygon, holes included);
    nothing is simplified or replaced by a bounding box.
    """
    documents = []
    for spec in BOUNDARY_FILES:
        collection = load_feature_collection(spec["file"])
        if collection.get("type") != "FeatureCollection" or len(collection.get("features", [])) != 1:
            raise ValueError(f"{spec['file']} is not a one-feature FeatureCollection")
        feature = collection["features"][0]
        properties = feature.get("properties", {})
        documents.append({
            "_id": spec["_id"],
            "kind": spec["kind"],
            "shortName": spec["short"],
            "name": properties.get("NAME"),
            "geoid": properties.get("GEOID"),
            "sourceFile": spec["file"],
            "source": "U.S. Census Bureau TIGERweb (supplied with Chapter 18a)",
            "geometry": feature["geometry"],
        })
    return documents
