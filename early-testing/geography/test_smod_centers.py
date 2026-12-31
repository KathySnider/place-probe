import json
import sys
from pathlib import Path

import numpy as np
import rasterio
from pyproj import Transformer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.paths import OSM_CACHE

URL = (
    "https://jrc-ghsl.s3.eu-central-1.amazonaws.com/"
    "ghs-smod/r2023a/54009/1000m/2020/"
    "GHS_SMOD_E2020_GLOBE_R2023A_54009_1000_V2_0.tif"
)

NODES = {
    "Flagstaff": 2131573925,
    "Truckee": 141037345,
    "Telluride": 151945795,
    "Marquette": 153528543,
    "Duluth": 19188464,
    "Fargo": 151568544,
    "Bend": 150949235,
    "Leavenworth": 150977117,
    "Roslyn": 48658972,
}

CLASSES = {
    10: "Water",
    11: "Very low density rural",
    12: "Low density rural",
    13: "Rural cluster",
    21: "Suburban or peri-urban",
    22: "Semi-dense urban cluster",
    23: "Dense urban cluster",
    30: "Urban centre",
}

data = json.loads(
    (OSM_CACHE / "us_test_place_nodes.json")
    .read_text(encoding="utf-8")
)

nodes = {e["id"]: e for e in data["elements"]}

with rasterio.Env(
    GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
    CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
):
    with rasterio.open(URL) as ds:

        print("CRS:", ds.crs)
        print("Resolution:", ds.res)
        print("Shape:", ds.shape)
        print("NoData:", ds.nodata)

        transform = Transformer.from_crs(
            "EPSG:4326", ds.crs, always_xy=True
        )

        print(
            f"\n{'Town':14s} {'Row':>8s} {'Column':>8s}"
            f" {'Class':>6s}  Description"
        )

        for name, node_id in NODES.items():

            node = nodes[node_id]

            x, y = transform.transform(
                node["lon"], node["lat"]
            )

            row, col = ds.index(x, y)

            value = next(
                ds.sample([(x, y)], masked=True)
            )[0]

            if np.ma.is_masked(value):
                print(f"{name:14s} NoData")
                continue

            code = int(value)

            print(
                f"{name:14s} {row:8d} {col:8d}"
                f" {code:6d}  "
                f"{CLASSES.get(code, 'Unknown')}"
            )