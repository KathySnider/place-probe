import csv
import json
import math
import sys
import zipfile
from pathlib import Path

import numpy as np
import requests
from pyproj import Transformer
from rasterio.io import ZipMemoryFile

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from common.paths import CACHE_ROOT
from common.us_test_places import PLACES

BASE = (
    "https://ftp.prism.oregonstate.edu/"
    "normals/us/800m"
)

PRISM = CACHE_ROOT / "prism"
NOAA = CACHE_ROOT / "noaa"
NORMALS = NOAA / "normals_1991-2020_v1.0.1"

RADIUS_KM = 50

# Population-center elevations from our previous USGS test.
ELEVATIONS = {
    "Flagstaff": 7004.9,
    "Truckee": 5984.3,
    "Telluride": 8774.3,
    "Marquette": 764.3,
    "Duluth": 1055.4,
    "Fargo": 903.9,
    "Bend": 3651.0,
    "Leavenworth": 1182.5,
    "Roslyn": 2251.6,
}

locations = json.loads(
    (PRISM / "us_test_location_comparison_1991-2020.json")
    .read_text(encoding="utf-8")
)["results"]


def distance_km(lat1, lon1, lat2, lon2):

    p1, p2 = map(math.radians, (lat1, lat2))
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)

    a = (
        math.sin(dp / 2) ** 2
        + math.cos(p1) * math.cos(p2)
        * math.sin(dl / 2) ** 2
    )

    return 6371.0088 * 2 * math.asin(
        math.sqrt(min(1.0, a))
    )


def get_archive(var):

    filename = f"prism_{var}_us_30s_202001_avg_30y.zip"
    path = PRISM / filename

    if path.exists():
        if not zipfile.is_zipfile(path):
            raise ValueError(f"Invalid archive: {path}")

        print(f"Cached: {filename}")
        return path

    url = f"{BASE}/{var}/monthly/{filename}"
    tmp = path.with_suffix(".part")

    print(f"Downloading: {filename}", flush=True)

    with requests.get(url, stream=True, timeout=180) as response:
        response.raise_for_status()

        with tmp.open("wb") as file:
            for chunk in response.iter_content(1024 * 1024):
                file.write(chunk)

    if not zipfile.is_zipfile(tmp):
        raise ValueError(f"Invalid archive: {tmp}")

    tmp.replace(path)

    print(f"Downloaded: {path.stat().st_size / 1024**2:.1f} MiB")

    return path


# Load NOAA station metadata.

stations = {}

for line in (
    NORMALS / "mly_inventory_30yr.txt"
).read_text(encoding="utf-8").splitlines():

    parts = line.split(maxsplit=5)

    if len(parts) != 6:
        continue

    sid, lat, lon, elevation, state, name = parts

    elevation = float(elevation)

    stations[sid] = {
        "name": name.strip(),
        "latitude": float(lat),
        "longitude": float(lon),
        "elevation_ft": (
            elevation / 0.3048
            if elevation != -999.9 else None
        ),
    }


# Attach annual snowfall normals.

snow_stations = {}

with (
    NORMALS / "sea-snow-normal-custom-30yr.csv"
).open(encoding="utf-8-sig", newline="") as file:

    for row in csv.DictReader(file):

        sid = row["GHCN_ID"]
        value = row["ANN-SNOW-NORMAL"].strip()
        flag = row["comp_flag_ANN-SNOW-NORMAL"].strip()

        if (
            sid not in stations
            or not value
            or flag not in {"P", "S"}
        ):
            continue

        snow = float(value)

        if not math.isfinite(snow) or snow < 0:
            continue

        snow_stations[sid] = {
            **stations[sid],
            "snowfall_in": snow,
            "flag": flag,
            "years": int(row["years_ANN-SNOW-NORMAL"]),
        }


# Assemble town and candidate station locations.

points = {}
candidates = {}

for place in PLACES:

    town = place.name
    center = locations[town]["ppt"]["population"]

    lat = center["latitude"]
    lon = center["longitude"]

    points[town] = {
        "latitude": lat,
        "longitude": lon,
    }

    nearby = []

    for sid, station in snow_stations.items():

        distance = distance_km(
            lat, lon,
            station["latitude"],
            station["longitude"],
        )

        if distance <= RADIUS_KM:

            nearby.append((distance, sid))
            points[sid] = station.copy()

    candidates[town] = sorted(nearby)

print(f"Snowfall stations: {len(snow_stations):,}")
print(f"Unique locations to sample: {len(points)}")


# Sample January PRISM climate at every location.

for var in ("ppt", "tmean"):

    path = get_archive(var)

    with zipfile.ZipFile(path) as archive:
        raster = next(
            name for name in archive.namelist()
            if name.lower().endswith((".tif", ".bil"))
        )

    with ZipMemoryFile(path.read_bytes()) as z:
        with z.open(raster) as src:

            transform = Transformer.from_crs(
                "EPSG:4326", src.crs, always_xy=True
            )

            print(f"Sampling: {raster}", flush=True)

            for point in points.values():

                x, y = transform.transform(
                    point["longitude"],
                    point["latitude"],
                )

                value = next(
                    src.sample([(x, y)], masked=True)
                )[0]

                if (
                    np.ma.is_masked(value)
                    or not np.isfinite(value)
                ):
                    point[var] = None
                    continue

                point[var] = (
                    float(value) / 25.4
                    if var == "ppt"
                    else float(value) * 9 / 5 + 32
                )


# Compare candidates, without ranking their suitability.

results = {}

for place in PLACES:

    town = place.name
    center = points[town]

    print(f"\n{town}")

    if center["ppt"] is None or center["tmean"] is None:
        print("Missing town climate data")
        continue

    print(f"  Elevation: {ELEVATIONS[town]:.0f} ft")
    print(f"  January temperature: {center['tmean']:.2f} F")
    print(f"  January precipitation: {center['ppt']:.2f} in")
    print(f"  Candidate stations: {len(candidates[town])}")

    print(
        f"\n{'Station':12s} {'Dist km':>8s}"
        f" {'Elev diff':>9s} {'Jan F':>7s}"
        f" {'Diff F':>7s} {'Jan in':>7s}"
        f" {'Diff %':>8s} {'Snow in':>8s}"
        f" {'Quality':>8s}"
    )

    results[town] = {
        "center": center,
        "elevation_ft": ELEVATIONS[town],
        "stations": [],
    }

    for distance, sid in candidates[town]:

        station = points[sid]

        if (
            station["ppt"] is None
            or station["tmean"] is None
            or station["elevation_ft"] is None
        ):
            print(f"{sid}: incomplete data")
            continue

        elev_diff = (
            station["elevation_ft"] - ELEVATIONS[town]
        )

        temp_diff = station["tmean"] - center["tmean"]

        precip_diff = (
            100 * (station["ppt"] - center["ppt"])
            / center["ppt"]
            if center["ppt"] > 0 else None
        )

        pct = (
            f"{precip_diff:+.1f}"
            if precip_diff is not None else "N/A"
        )

        quality = f"{station['flag']}/{station['years']}"

        print(
            f"{sid:12s} {distance:8.2f}"
            f" {elev_diff:+9.0f}"
            f" {station['tmean']:7.2f}"
            f" {temp_diff:+7.2f}"
            f" {station['ppt']:7.2f}"
            f" {pct:>8s}"
            f" {station['snowfall_in']:8.2f}"
            f" {quality:>8s}"
        )

        results[town]["stations"].append({
            "station_id": sid,
            **station,
            "distance_km": distance,
            "elevation_difference_ft": elev_diff,
            "temperature_difference_f": temp_diff,
            "precipitation_difference_pct": precip_diff,
        })


path = PRISM / "us_test_snow_station_climate_january.json"

path.write_text(
    json.dumps({
        "period": "1991-2020",
        "month": 1,
        "radius_km": RADIUS_KM,
        "results": results,
    }, indent=2),
    encoding="utf-8",
)

print(f"\nCache: {path}")