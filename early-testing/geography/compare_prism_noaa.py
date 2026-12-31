import json
import sys
import zipfile
from pathlib import Path
from statistics import mean

from rasterio.io import ZipMemoryFile
from pyproj import Transformer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.paths import CACHE_ROOT

NOAA = CACHE_ROOT / "noaa"
PRISM = CACHE_ROOT / "prism"

nearby = json.loads(
    (NOAA / "us_test_nearby_stations.json")
    .read_text(encoding="utf-8")
)

stations = []

for town, candidates in nearby.items():

    path = NOAA / (
        f"{town.lower()}_nearby_normals_1991-2020.json"
    )

    records = {
        r["STATION"]: r
        for r in json.loads(path.read_text(encoding="utf-8"))
    }

    for s in candidates:

        diff = s["elevation_difference_ft"]

        if (
            s["distance_km"] > 15
            or diff is None
            or abs(diff) > 500
        ):
            continue

        r = records.get(s["id"])

        if not r:
            continue

        stations.append({
            "town": town,
            "id": s["id"],
            "name": s["name"],
            "latitude": float(r["LATITUDE"]),
            "longitude": float(r["LONGITUDE"]),
            "distance_km": s["distance_km"],
            "elevation_difference_ft": diff,
            "noaa": r,
        })


for variable in ("ppt", "tmean"):

    path = PRISM / (
        f"prism_{variable}_us_30s_2020_avg_30y.zip"
    )

    data = path.read_bytes()

    with zipfile.ZipFile(path) as archive:
        tif = next(
            n for n in archive.namelist()
            if n.lower().endswith(".tif")
        )

    with ZipMemoryFile(data) as z:
        with z.open(tif) as src:

            transform = Transformer.from_crs(
                "EPSG:4326", src.crs,
                always_xy=True,
            )

            for s in stations:

                x, y = transform.transform(
                    s["longitude"], s["latitude"]
                )

                value = next(
                    src.sample([(x, y)], masked=True)
                )[0]

                if bool(getattr(value, "mask", False)):
                    s[variable] = None
                    continue

                value = float(value)

                s[variable] = (
                    value / 25.4
                    if variable == "ppt"
                    else value * 1.8 + 32
                )


def compare(s, prism_key, noaa_key):

    r = s["noaa"]

    flag = r.get(f"comp_flag_{noaa_key}", "").strip()
    raw = r.get(noaa_key)
    prism = s.get(prism_key)

    if raw is None or str(raw).strip() == "":
        return None

    observed = float(raw)

    if observed <= -9999 or prism is None:
        return None

    return {
        "observed": observed,
        "prism": prism,
        "error": prism - observed,
        "flag": flag,
    }


for variable, key, label in [
    ("ppt", "ANN-PRCP-NORMAL", "Precipitation (inches)"),
    ("tmean", "ANN-TAVG-NORMAL", "Temperature (F)"),
]:

    print(f"\n{label}")

    print(
        f"{'Town':14s} {'Station':12s}"
        f" {'NOAA':>9s} {'PRISM':>9s}"
        f" {'Diff':>9s} {'Flag':>5s}"
    )

    errors = []

    for s in stations:

        result = compare(s, variable, key)

        if result is None:
            continue

        flag = result["flag"]
        error = result["error"]

        print(
            f"{s['town']:14s} {s['id']:12s}"
            f" {result['observed']:9.2f}"
            f" {result['prism']:9.2f}"
            f" {error:+9.2f} {flag:>5s}"
        )

        if flag in ("S", "R"):
            errors.append(error)

    if errors:
        print(f"\nS/R references: {len(errors)}")
        print(f"Bias: {mean(errors):+.3f}")
        print(f"MAE:  {mean(map(abs, errors)):.3f}")


path = PRISM / "us_test_noaa_comparison_1991-2020.json"

path.write_text(
    json.dumps(stations, indent=2),
    encoding="utf-8",
)

print(f"\nCache: {path}")