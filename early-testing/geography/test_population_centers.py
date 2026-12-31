import json
import sys
from pathlib import Path

import numpy as np
import rasterio
from rasterio.windows import Window, from_bounds, bounds
from pyproj import Transformer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.paths import GHSL_CACHE

POP_URL = (
    "https://jrc-ghsl.s3.eu-central-1.amazonaws.com/"
    "ghs-pop/r2023a/54009/100m/2020/"
    "GHS_POP_E2020_GLOBE_R2023A_54009_100_V1_0.tif"
)

clusters = json.loads(
    (GHSL_CACHE / "us_test_smod_clusters_2020.json")
    .read_text(encoding="utf-8")
)

results = {}

with rasterio.Env(
    GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
    CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
):
    with rasterio.open(clusters["source"]) as smod, \
         rasterio.open(POP_URL) as pop:

        print("Population CRS:", pop.crs)
        print("Population resolution:", pop.res)
        print("Population NoData:", pop.nodata)

        if smod.crs != pop.crs:
            raise ValueError("CRS mismatch")

        if pop.res != (100.0, 100.0):
            raise ValueError("Unexpected population resolution")

        to_latlon = Transformer.from_crs(
            pop.crs, "EPSG:4326", always_xy=True
        )

        for name, settlement in clusters["settlements"].items():

            print(f"\n{name}")

            cells = np.asarray(settlement["cells"])

            r0, c0 = cells.min(axis=0)
            r1, c1 = cells.max(axis=0)

            height = int(r1 - r0 + 1)
            width = int(c1 - c0 + 1)

            # Construct the settlement's 1 km cell mask.
            mask = np.zeros((height, width), dtype=bool)

            mask[
                cells[:, 0] - r0,
                cells[:, 1] - c0,
            ] = True

            sw = Window(c0, r0, width, height)

            # Find the corresponding 100 m raster window.
            pw = from_bounds(
                *bounds(sw, smod.transform),
                transform=pop.transform,
            )

            raw = np.array([
                pw.col_off, pw.row_off,
                pw.width, pw.height,
            ])

            rounded = np.rint(raw)

            if not np.allclose(
                raw, rounded, atol=1e-6, rtol=0
            ):
                raise ValueError(f"Grid misalignment: {name}")

            pw = Window(*map(int, rounded))

            # Each 1 km cell contains 10 x 10 population cells.
            fine_mask = np.repeat(
                np.repeat(mask, 10, axis=0),
                10, axis=1,
            )

            data = pop.read(1, window=pw, masked=True)

            if data.shape != fine_mask.shape:
                raise ValueError(f"Shape mismatch: {name}")

            values = data.data.astype(float)

            valid = (
                ~np.ma.getmaskarray(data)
                & np.isfinite(values)
                & (values >= 0)
            )

            missing = np.count_nonzero(fine_mask & ~valid)

            included = fine_mask & valid & (values > 0)

            rows, cols = np.where(included)
            weights = values[included]

            population = weights.sum()

            print(f"  Settlement area: {len(cells)} km2")
            print(f"  Populated 100 m cells: {len(weights)}")
            print(f"  Missing population cells: {missing}")
            print(f"  GHSL population: {population:,.1f}")

            if missing:
                print("  WARNING: Incomplete population coverage")

            if population <= 0:
                print("  No population found")
                continue

            # Calculate the center using population weights
            # in the native equal-area projection.
            affine = pop.window_transform(pw)

            xs, ys = affine * (cols + 0.5, rows + 0.5)

            center_x = np.average(xs, weights=weights)
            center_y = np.average(ys, weights=weights)

            lon, lat = to_latlon.transform(center_x, center_y)

            print(f"  Population center: {lat:.6f}, {lon:.6f}")

            results[name] = {
                "latitude": float(lat),
                "longitude": float(lon),
                "population": float(population),
                "populated_cells": len(weights),
                "missing_cells": int(missing),
                "settlement_cells": len(cells),
            }

path = GHSL_CACHE / "us_test_population_centers_2020.json"

path.write_text(
    json.dumps({
        "source": POP_URL,
        "year": 2020,
        "centers": results,
    }, indent=2),
    encoding="utf-8",
)

print(f"\nCache: {path}")