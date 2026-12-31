import ast
import sys
import time
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio

from pyproj import Transformer, Geod
from rasterio.features import geometry_mask, geometry_window
from shapely.geometry import Point, mapping

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common.paths import CACHE_ROOT, GHSL_CACHE

# Reuse our existing GHSL URL.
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

TOWNS = {
    "Roslyn", "Leavenworth", "Camas", "Lacey",
    "Snohomish", "Woodinville", "Vancouver",
}

boundaries = gpd.read_file(
    CACHE_ROOT / "census" / "tl_2020_53_place.zip"
)

census = pd.read_csv(
    CACHE_ROOT / "census" / "washington_places.csv",
    dtype={"geoid": str},
).set_index("geoid")

boundaries = boundaries[
    boundaries["NAME"].isin(TOWNS)
].copy()

geod = Geod(ellps="WGS84")
results = []

start = time.perf_counter()

with rasterio.Env(
    GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
    CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
):
    with rasterio.open(POP_URL) as pop:

        if pop.res != (100.0, 100.0):
            raise ValueError("Unexpected population resolution")

        boundaries = boundaries.to_crs(pop.crs)

        to_wgs84 = Transformer.from_crs(
            pop.crs, "EPSG:4326", always_xy=True
        )

        for _, place in boundaries.iterrows():

            name = place["NAME"]
            geoid = place["GEOID"]

            shape = mapping(place.geometry)
            window = geometry_window(pop, [shape])
            affine = pop.window_transform(window)

            data = pop.read(
                1, window=window, masked=True
            )

            inside = geometry_mask(
                [shape],
                out_shape=data.shape,
                transform=affine,
                invert=True,
                all_touched=False,
            )

            valid = (
                ~np.ma.getmaskarray(data)
                & np.isfinite(data.data)
                & (data.data >= 0)
            )

            populated = inside & valid & (data.data > 0)

            missing = int((inside & ~valid).sum())

            rows, cols = np.where(populated)

            weights = data.data[populated].astype(float)

            population = weights.sum()

            print(f"\n{name}")

            if population <= 0:
                print("  No detected population")
                continue

            xs, ys = rasterio.transform.xy(
                affine, rows, cols
            )

            x = np.average(xs, weights=weights)
            y = np.average(ys, weights=weights)

            lon, lat = to_wgs84.transform(x, y)

            ref = census.loc[geoid]

            _, _, distance = geod.inv(
                float(ref["lng"]),
                float(ref["lat"]),
                lon, lat,
            )

            center_inside = place.geometry.covers(
                Point(x, y)
            )

            print(f"  Census population: {ref['population']:,}")
            print(f"  GHSL population:   {population:,.1f}")
            print(f"  Populated cells:   {len(weights):,}")
            print(f"  Missing cells:     {missing:,}")
            print(f"  Census anchor:     {ref['lat']}, {ref['lng']}")
            print(f"  Population center: {lat:.6f}, {lon:.6f}")
            print(f"  Anchor difference: {distance / 1000:.3f} km")
            print(f"  Center inside boundary: {center_inside}")

            results.append({
                "geoid": geoid,
                "name": name,
                "census_population": ref["population"],
                "ghsl_population": population,
                "census_lat": ref["lat"],
                "census_lon": ref["lng"],
                "latitude": lat,
                "longitude": lon,
                "anchor_difference_km": distance / 1000,
                "center_inside": center_inside,
                "missing_cells": missing,
            })

path = GHSL_CACHE / "wa_boundary_population_centers_2020.csv"

pd.DataFrame(results).to_csv(path, index=False)

print(f"\nCache: {path}")
print(f"Elapsed: {time.perf_counter() - start:.1f} sec")