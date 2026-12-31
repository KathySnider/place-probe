import argparse
import ast
import csv
import math
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np
import rasterio
from pyproj import Transformer
from rasterio.windows import Window

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common.paths import GHSL_CACHE, CACHE_ROOT

# Reuse the existing population URL without executing
# test_population_centers.py.
tree = ast.parse(
    Path(__file__).with_name(
        "test_population_centers.py"
    ).read_text(encoding="utf-8")
)

POP_URL = next(
    ast.literal_eval(node.value)
    for node in tree.body
    if isinstance(node, ast.Assign)
    and any(
        isinstance(t, ast.Name) and t.id == "POP_URL"
        for t in node.targets
    )
)

SOURCE = CACHE_ROOT / "osm" / "washington_places.csv"

OUTPUT = (
    GHSL_CACHE / "washington_hamlet_population_2020.csv"
)

GHSL_CACHE.mkdir(parents=True, exist_ok=True)

parser = argparse.ArgumentParser()
parser.add_argument("--limit", type=int)
args = parser.parse_args()

FIELDS = [
    "osm_id",
    "name",
    "latitude",
    "longitude",
    "wikidata",
    "seed_population",
    "population_500m",
    "population_1000m",
    "nearest_populated_m",
    "missing_cells_1000m",
]

with SOURCE.open(encoding="utf-8-sig", newline="") as f:
    hamlets = [
        row for row in csv.DictReader(f)
        if row["place"] == "hamlet"
    ]

completed = {}

if OUTPUT.exists():
    with OUTPUT.open(encoding="utf-8", newline="") as f:
        completed = {
            row["osm_id"]: row
            for row in csv.DictReader(f)
        }

print(f"Hamlets: {len(hamlets):,}")
print(f"Already cached: {len(completed):,}")

start = time.perf_counter()

with rasterio.Env(
    GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
    CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
):
    with rasterio.open(POP_URL) as pop:

        if pop.res != (100.0, 100.0):
            raise ValueError("Unexpected population resolution")

        if pop.transform.b != 0 or pop.transform.d != 0:
            raise ValueError("Unexpected rotated raster")

        transform = Transformer.from_crs(
            "EPSG:4326", pop.crs, always_xy=True
        )

        block_height, block_width = pop.block_shapes[0]

        print("Block shape:", pop.block_shapes[0])

        pending = []

        for h in hamlets:

            if h["osm_id"] in completed:
                continue

            x, y = transform.transform(
                float(h["longitude"]),
                float(h["latitude"]),
            )

            row, col = pop.index(x, y)

            pending.append((row, col, x, y, h))

        pending.sort(
            key=lambda v: (
                v[0] // block_height,
                v[1] // block_width,
                v[0],
                v[1],
            )
        )

        if args.limit is not None:
            pending = pending[:args.limit]

        new_file = not OUTPUT.exists() or OUTPUT.stat().st_size == 0

        with OUTPUT.open(
            "a", encoding="utf-8", newline=""
        ) as f:

            writer = csv.DictWriter(f, fieldnames=FIELDS)

            if new_file:
                writer.writeheader()

            for i, (row, col, x, y, h) in enumerate(
                pending, 1
            ):

                # Read a 23 x 23 cell neighborhood.
                window = Window(
                    col - 11, row - 11, 23, 23
                )

                data = pop.read(
                    1, window=window, masked=True
                )

                affine = pop.window_transform(window)

                rows, cols = np.indices(data.shape)

                xs = affine.c + (cols + 0.5) * affine.a
                ys = affine.f + (rows + 0.5) * affine.e

                distance = np.hypot(xs - x, ys - y)

                valid = (
                    ~np.ma.getmaskarray(data)
                    & np.isfinite(data.data)
                    & (data.data >= 0)
                )

                within500 = distance <= 500
                within1000 = distance <= 1000

                populated = (
                    valid
                    & within1000
                    & (data.data > 0)
                )

                seed = (
                    float(data.data[11, 11])
                    if valid[11, 11]
                    else ""
                )

                p500 = float(
                    data.data[valid & within500].sum()
                )

                p1000 = float(
                    data.data[valid & within1000].sum()
                )

                missing = int(
                    (within1000 & ~valid).sum()
                )

                nearest = (
                    round(float(distance[populated].min()), 1)
                    if populated.any()
                    else ""
                )

                record = {
                    "osm_id": h["osm_id"],
                    "name": h["name"],
                    "latitude": h["latitude"],
                    "longitude": h["longitude"],
                    "wikidata": h.get("wikidata", ""),
                    "seed_population": seed,
                    "population_500m": round(p500, 2),
                    "population_1000m": round(p1000, 2),
                    "nearest_populated_m": nearest,
                    "missing_cells_1000m": missing,
                }

                writer.writerow(record)
                f.flush()

                completed[h["osm_id"]] = record

                print(
                    f"{i:4d}/{len(pending)} "
                    f"{h['name']:25s}"
                    f" 500m={p500:8.1f}"
                    f" 1km={p1000:8.1f}"
                    f" missing={missing}",
                    flush=True,
                )

counts = Counter()

for record in completed.values():

    population = float(record["population_1000m"])

    if int(record["missing_cells_1000m"]) > 0:
        counts["Incomplete coverage"] += 1
    elif population == 0:
        counts["Zero"] += 1
    elif population < 10:
        counts["Under 10"] += 1
    elif population < 50:
        counts["10-49"] += 1
    elif population < 100:
        counts["50-99"] += 1
    elif population < 500:
        counts["100-499"] += 1
    else:
        counts["500+"] += 1

print("\nPopulation within approximately 1 km:")

for label in [
    "Zero", "Under 10", "10-49", "50-99",
    "100-499", "500+", "Incomplete coverage"
]:
    print(f"  {label:22s} {counts[label]:5,d}")

print(f"\nCompleted: {len(completed)}/{len(hamlets)}")
print(f"Cache: {OUTPUT}")
print(f"Elapsed: {time.perf_counter() - start:.1f} sec")