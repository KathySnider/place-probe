import json
import sys
from collections import deque
from pathlib import Path

import numpy as np
import rasterio
from rasterio.windows import Window

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.paths import GHSL_CACHE

URL = (
    "https://jrc-ghsl.s3.eu-central-1.amazonaws.com/"
    "ghs-smod/r2023a/54009/1000m/2020/"
    "GHS_SMOD_E2020_GLOBE_R2023A_54009_1000_V2_0.tif"
)

# Native raster indices established by the previous test.
SEEDS = {
    "Flagstaff":   (4754, 8168),
    "Truckee":     (4285, 7771),
    "Telluride":   (4442, 8716),
    "Marquette":   (3493, 11103),
    "Duluth":      (3467, 10750),
    "Fargo":       (3457, 10387),
    "Bend":        (3762, 8142),
    "Leavenworth": (3380, 8581),
    "Roslyn":      (3420, 8513),
}

URBAN = {21, 22, 23, 30}
RURAL = {13}

GHSL_CACHE.mkdir(parents=True, exist_ok=True)
CACHE = GHSL_CACHE / "us_test_smod_clusters_2020.json"


def connected_component(mask, seed):

    rows, cols = mask.shape
    visited = {seed}
    pending = deque([seed])

    while pending:

        r, c = pending.popleft()

        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):

                if dr == 0 and dc == 0:
                    continue

                nr, nc = r + dr, c + dc

                if not (0 <= nr < rows and 0 <= nc < cols):
                    continue

                if mask[nr, nc] and (nr, nc) not in visited:
                    visited.add((nr, nc))
                    pending.append((nr, nc))

    return visited


results = {}

with rasterio.Env(
    GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
    CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
):
    with rasterio.open(URL) as ds:

        for name, (row, col) in SEEDS.items():

            print(f"\n{name}")

            code = int(ds.read(
                1, window=Window(col, row, 1, 1)
            )[0, 0])

            print(f"  Seed class: {code}")

            if code in URBAN:
                allowed = URBAN
            elif code in RURAL:
                allowed = RURAL
            else:
                print("  Requires alternative discovery")

                neighborhood = ds.read(
                    1,
                    window=Window(col - 3, row - 3, 7, 7),
                )

                print("  Surrounding 7 x 7 cells:")
                print(neighborhood)
                continue

            radius = 16

            while radius <= 256:

                width = 2 * radius + 1
                r0 = row - radius
                c0 = col - radius

                window = Window(c0, r0, width, width)

                data = ds.read(1, window=window)

                mask = np.isin(data, list(allowed))

                component = connected_component(
                    mask, (radius, radius)
                )

                touches_edge = any(
                    r == 0 or c == 0
                    or r == width - 1
                    or c == width - 1
                    for r, c in component
                )

                if touches_edge:
                    print(
                        f"  Window radius {radius}: "
                        "expanding"
                    )
                    radius *= 2
                    continue

                cells = sorted(
                    (r0 + r, c0 + c)
                    for r, c in component
                )

                results[name] = {
                    "seed": [row, col],
                    "seed_class": code,
                    "allowed_classes": sorted(allowed),
                    "cells": cells,
                }

                print(f"  Settlement cells: {len(cells)}")
                print(f"  Settlement area: {len(cells)} km2")
                break

            else:
                print("  Settlement unresolved: window limit")

payload = {
    "source": URL,
    "year": 2020,
    "connectivity": 8,
    "resolution_m": 1000,
    "settlements": results,
}

CACHE.write_text(
    json.dumps(payload, indent=2),
    encoding="utf-8",
)

print(f"\nResolved: {len(results)}/{len(SEEDS)}")
print(f"Cache: {CACHE}")