import json
import sys
import time
from pathlib import Path

import numpy as np
import rasterio
from pyproj import Transformer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.paths import CACHE_ROOT

BASE = (
    "https://os.zhdk.cloud.switch.ch/chelsav2/"
    "GLOBAL/climatologies/1981-2010/bio"
)

stations = json.loads(
    (CACHE_ROOT / "daymet" /
     "us_test_noaa_comparison_1991-2020.json")
    .read_text(encoding="utf-8")
)

print(f"Stations: {len(stations)}")

with rasterio.Env(
    GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
    CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
    GDAL_HTTP_CONNECTTIMEOUT="15",
    GDAL_HTTP_TIMEOUT="60",
    GDAL_HTTP_MAX_RETRY="2",
    CPL_VSIL_CURL_USE_HEAD="NO",
):

    for year in (1981,):

        for var in ("bio1", "bio12"):

            filename = (
                f"CHELSA_{var}_1981-2010_V.2.1.tif"
            )

            url = f"{BASE}/{filename}"

            print(f"\n{filename}", flush=True)

            start = time.perf_counter()

            print("URL:", url)
            with rasterio.open("/vsicurl/" + url) as src:

                print("CRS:", src.crs)
                print("Resolution:", src.res)
                print("Scale:", src.scales)
                print("Offset:", src.offsets)
                print("Units:", src.units)
                print("NoData:", src.nodata)
                print("Block shape:", src.block_shapes)
                print("Band tags:", src.tags(1))

                transform = Transformer.from_crs(
                    "EPSG:4326", src.crs,
                    always_xy=True,
                )

                points = [
                    transform.transform(
                        s["longitude"], s["latitude"]
                    )
                    for s in stations
                ]

                valid = 0

                for s, sample in zip(
                    stations,
                    src.sample(points, masked=True),
                ):

                    raw = sample[0]

                    if np.ma.is_masked(raw):
                        continue

                    value = (
                        float(raw) * src.scales[0]
                        + src.offsets[0]
                    )

                    valid += 1

                    if s["town"] == "Truckee":
                        print(
                            f"  {s['name']}: "
                            f"raw={raw}, scaled={value}"
                        )

                print(f"Valid stations: {valid}/{len(stations)}")

            elapsed = time.perf_counter() - start

            print(f"Elapsed: {elapsed:.2f} sec")