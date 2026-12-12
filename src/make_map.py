"""Draw the five locations over the supplied boundaries (no database needed).

Two panels, Akron area and Kent area, in the style of the Chapter 18a figure:
county = light green fill, city = solid blue outline, ZCTA = dashed orange.
The picture only illustrates the data; MongoDB decides membership.

Run from the project root:  python src/make_map.py
Output: results/figure_boundaries_map.png
"""
import math

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import PathPatch
from matplotlib.path import Path as MplPath

from geofence.config import RESULTS_DIR
from geofence.data import load_addresses, load_feature_collection

PANELS = [
    {"title": "Akron area (Summit County)", "county": "summit.geojson", "city": "akron.geojson",
     "zcta": "zcta-44312.geojson", "lon": (-81.53, -81.37), "lat": (40.985, 41.085),
     "points": ["ellet", "springfield"], "city_label": "Akron city limits", "zcta_label": "ZCTA 44312"},
    {"title": "Kent area (Portage County)", "county": "portage.geojson", "city": "kent.geojson",
     "zcta": "zcta-44240.geojson", "lon": (-81.415, -81.285), "lat": (41.085, 41.19),
     "points": ["kent-city-hall", "brimfield", "lions"], "city_label": "Kent city limits",
     "zcta_label": "ZCTA 44240"},
]
LABELS = {"ellet": "A1 Ellet Community Center", "springfield": "A2 Springfield Township Hall",
          "kent-city-hall": "K1 Kent City Hall", "brimfield": "K2 Brimfield Community Center",
          "lions": "K3 Lions Community Park"}
OFFSETS = {"ellet": (8, 6), "springfield": (8, -12), "kent-city-hall": (8, 6),
           "brimfield": (8, 8), "lions": (8, -14)}


def polygons(file_name):
    geometry = load_feature_collection(file_name)["features"][0]["geometry"]
    return [geometry["coordinates"]] if geometry["type"] == "Polygon" else geometry["coordinates"]


def fill(ax, file_name, **style):
    for polygon in polygons(file_name):
        vertices, codes = [], []
        for ring in polygon:  # exterior ring, then holes; even-odd fill leaves holes empty
            vertices += ring
            codes += [MplPath.MOVETO] + [MplPath.LINETO] * (len(ring) - 2) + [MplPath.CLOSEPOLY]
        ax.add_patch(PathPatch(MplPath(vertices, codes), **style))


def outline(ax, file_name, label, **style):
    first = True
    for polygon in polygons(file_name):
        for ring in polygon:
            xs, ys = zip(*ring)
            ax.plot(xs, ys, label=label if first else None, **style)
            first = False


def main():
    places = {p["_id"]: p for p in load_addresses()}
    fig, axes = plt.subplots(1, 2, figsize=(13, 6.2))
    for ax, panel in zip(axes, PANELS):
        fill(ax, panel["county"], facecolor="#d9efd3", edgecolor="#6aa75b", linewidth=1, label="County")
        outline(ax, panel["zcta"], panel["zcta_label"], color="#e07b1a", linestyle="--", linewidth=1.4)
        outline(ax, panel["city"], panel["city_label"], color="#1f5fbf", linewidth=1.6)
        for place_id in panel["points"]:
            lon, lat = places[place_id]["location"]["coordinates"]
            ax.plot(lon, lat, "o", color="#b3122e", markersize=7, zorder=5)
            ax.annotate(LABELS[place_id], (lon, lat), xytext=OFFSETS[place_id], textcoords="offset points",
                        fontsize=9, zorder=6, bbox={"boxstyle": "round,pad=0.2", "fc": "white", "alpha": 0.85})
        ax.set_xlim(*panel["lon"])
        ax.set_ylim(*panel["lat"])
        ax.set_aspect(1 / math.cos(math.radians(sum(panel["lat"]) / 2)))
        ax.set_title(panel["title"], fontsize=12)
        ax.set_xlabel("Longitude")
        ax.set_ylabel("Latitude")
        ax.legend(loc="lower left", fontsize=8, framealpha=0.9)
        ax.tick_params(labelsize=8)
    fig.suptitle("Supplied boundaries and the five public locations (data: U.S. Census TIGERweb, Chapter 18a)",
                 fontsize=11)
    fig.tight_layout()
    RESULTS_DIR.mkdir(exist_ok=True)
    out = RESULTS_DIR / "figure_boundaries_map.png"
    fig.savefig(out, dpi=160)
    print(f"Saved {out.relative_to(RESULTS_DIR.parent)}")


if __name__ == "__main__":
    main()
