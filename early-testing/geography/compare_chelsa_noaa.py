import json
import math
import sys
from pathlib import Path
from statistics import mean

import numpy as np
import rasterio
from pyproj import Transformer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.paths import CACHE_ROOT

CACHE = CACHE_ROOT / "chelsa"
CACHE.mkdir(parents=True, exist_ok=True)

BASE = (
    "https://os.zhdk.cloud.switch.ch/"
    "chelsav2/GLOBAL/climatologies/1981-2010/bio"
)

modern = json.loads(
    (CACHE_ROOT / "daymet" /
     "us_test_noaa_comparison_1991-2020.json")
    .read_text(encoding="utf-8")
)

towns = {s["id"]: s["town"] for s in modern}

historical = json.loads(
    (CACHE_ROOT / "noaa" /
     "us_test_normals_1981-2010.json")
    .read_text(encoding="utf-8")
)

stations = [
    {
        "town": towns[r["STATION"]],
        "id": r["STATION"],
        "latitude": float(r["LATITUDE"]),
        "longitude": float(r["LONGITUDE"]),
        "noaa": r,
    }
    for r in historical
    if r["STATION"] in towns
]

stations.sort(key=lambda s: (s["town"], s["id"]))

path = CACHE / "us_test_noaa_comparison_1981-2010.json"

if path.exists():

    stations = json.loads(
        path.read_text(encoding="utf-8")
    )

    print("CHELSA: cached")

else:

    with rasterio.Env(
        GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
        CPL_VSIL_CURL_USE_HEAD="NO",
        GDAL_HTTP_TIMEOUT="60",
        GDAL_HTTP_MAX_RETRY="2",
    ):

        for var in ("bio1", "bio12"):

            url = (
                f"{BASE}/CHELSA_{var}_1981-2010_V.2.1.tif"
            )

            print(f"Sampling {var}...", flush=True)

            with rasterio.open("/vsicurl/" + url) as src:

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

                for s, sample in zip(
                    stations,
                    src.sample(points, masked=True),
                ):

                    raw = sample[0]

                    s[var] = None

                    if np.ma.is_masked(raw):
                        continue

                    value = (
                        float(raw) * src.scales[0]
                        + src.offsets[0]
                    )

                    if not math.isfinite(value):
                        continue

                    if var == "bio1":

                        if -90 < value < 65:
                            s[var] = value * 1.8 + 32

                    else:

                        if 0 <= value < 30000:
                            s[var] = value / 25.4

    tmp = path.with_suffix(".tmp")

    tmp.write_text(
        json.dumps(stations, indent=2),
        encoding="utf-8",
    )

    tmp.replace(path)


for variable, key, label in [
    ("bio12", "ANN-PRCP-NORMAL", "Precipitation (inches)"),
    ("bio1", "ANN-TAVG-NORMAL", "Temperature (F)"),
]:

    print(f"\n{label} -- 1981-2010")

    print(
        f"{'Town':14s} {'Station':12s}"
        f" {'NOAA':>9s} {'CHELSA':>9s}"
        f" {'Diff':>9s} {'Flag':>5s}"
    )

    errors = []

    for s in stations:

        raw = s["noaa"].get(key)
        flag = s["noaa"].get(key + "_ATTRIBUTES", "").strip()
        modeled = s.get(variable)

        if raw is None or str(raw).strip() == "":
            continue

        observed = float(raw)

        if modeled is None or not math.isfinite(observed):
            continue

        if variable == "bio1" and not -130 < observed < 150:
            continue

        if variable == "bio12" and not 0 <= observed < 1200:
            continue

        error = modeled - observed

        print(
            f"{s['town']:14s} {s['id']:12s}"
            f" {observed:9.2f} {modeled:9.2f}"
            f" {error:+9.2f} {flag:>5s}"
        )

        if flag in ("C", "S", "R"):
            errors.append(error)

    if errors:

        print(f"\nC/S/R references: {len(errors)}")
        print(f"Bias: {mean(errors):+.3f}")
        print(f"MAE:  {mean(map(abs, errors)):.3f}")

print(f"\nCache: {path}")