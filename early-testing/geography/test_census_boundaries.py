import csv
import re
import sys
import unicodedata
from pathlib import Path
from collections import Counter, defaultdict

import geopandas as gpd
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common.paths import CACHE_ROOT

CACHE = CACHE_ROOT / "census"

boundaries = gpd.read_file(
    CACHE / "tl_2020_53_place.zip"
)

census = pd.read_csv(
    CACHE / "washington_places.csv",
    dtype={"geoid": str},
)

osm = pd.read_csv(
    CACHE_ROOT / "osm" / "washington_places.csv",
    dtype={"osm_id": str},
    keep_default_na=False,
)

TYPES = {
    "city", "town", "village", "hamlet",
    "suburb", "neighbourhood", "quarter",
    "locality", "isolated_dwelling",
}


def normalize(name):
    name = unicodedata.normalize("NFKC", name).casefold()
    return re.sub(r"[\W_]+", " ", name).strip()


boundary_ids = set(boundaries["GEOID"])
picker_ids = set(census["geoid"])

print("Boundary GEOIDs:", len(boundary_ids))
print("Picker GEOIDs:", len(picker_ids))
print("Missing from Picker:", len(boundary_ids - picker_ids))
print("Missing boundaries:", len(picker_ids - boundary_ids))

osm = osm[osm["place"].isin(TYPES)].copy()

# Transform OSM points into the boundary CRS.
points = gpd.GeoDataFrame(
    osm,
    geometry=gpd.points_from_xy(
        osm["longitude"], osm["latitude"]
    ),
    crs="EPSG:4326",
).to_crs(boundaries.crs)

# An intersection between a point and polygon means
# the point is inside or on the polygon boundary.
joined = gpd.sjoin(
    points,
    boundaries[["GEOID", "NAME", "geometry"]],
    how="inner",
    predicate="intersects",
)

inside = defaultdict(list)

for _, row in joined.iterrows():
    inside[row["GEOID"]].append(row)

by_name = defaultdict(list)

for _, row in points.iterrows():
    by_name[normalize(row["name"])].append(row)

counts = Counter()
results = []

WATCH = {
    "Roslyn",
    "Camas",
    "Lacey",
    "Snohomish",
    "Woodinville",
    "Leavenworth",
    "Vancouver",
}

for _, place in boundaries.iterrows():

    geoid = place["GEOID"]
    name = place["NAME"]

    candidates = by_name[normalize(name)]

    contained = [
        row for row in candidates
        if place.geometry.covers(row.geometry)
    ]

    if len(contained) == 1:
        status = "Unique name inside"

    elif len(contained) > 1:
        status = "Multiple names inside"

    elif candidates:
        status = "Name match outside"

    elif inside[geoid]:
        status = "Different names inside"

    else:
        status = "No OSM settlement inside"

    counts[status] += 1

    results.append({
        "geoid": geoid,
        "census_name": name,
        "status": status,
        "name_candidates": len(candidates),
        "matching_nodes_inside": len(contained),
        "all_nodes_inside": len(inside[geoid]),
        "matching_osm_ids": ";".join(
            row["osm_id"] for row in contained
        ),
    })

    if name in WATCH or len(contained) > 1:

        print(f"\n{name}: {status}")

        for row in candidates:
            print(
                f"  {row['osm_id']:12s}"
                f" {row['place']:15s}"
                f" inside={place.geometry.covers(row.geometry)}"
            )

print("\nBoundary matching results:")

for status, count in counts.most_common():
    print(f"  {status:28s} {count:5,d}")

print("\nPlaces with name matches only outside their boundaries:")

for row in results:
    if row["status"] == "Name match outside":
        print(f"  {row['census_name']}")

path = CACHE / "washington_boundary_matches_2020.csv"

with path.open("w", encoding="utf-8", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=list(results[0]))
    writer.writeheader()
    writer.writerows(results)

print(f"\nCache: {path}")