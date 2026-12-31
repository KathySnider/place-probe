import argparse
import csv
import json
import math
import sys
from pathlib import Path
from statistics import mean

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.paths import CACHE_ROOT
from common.us_test_places import PLACES

URL = "https://daymet.ornl.gov/single-pixel/api/data"

CACHE = CACHE_ROOT / "daymet"
CACHE.mkdir(parents=True, exist_ok=True)

stations = json.loads(
    (CACHE_ROOT / "prism" /
     "us_test_noaa_comparison_1991-2020.json")
    .read_text(encoding="utf-8")
)

YEARS = range(1991, 2021)

parser = argparse.ArgumentParser()
parser.add_argument(
    "--town",
    choices=[p.name for p in PLACES],
)
args = parser.parse_args()


def calculate(text):

    lines = text.splitlines()

    start = next(
        i for i, line in enumerate(lines)
        if line.strip().lower().startswith("year,")
    )

    records = csv.DictReader(
        lines[start:], skipinitialspace=True
    )

    temperatures = []
    precipitation = []
    dates = set()

    for row in records:

        row = {
            k.strip().lower(): v
            for k, v in row.items()
        }

        year = int(row["year"])
        day = int(row["yday"])

        tmin = float(row["tmin (deg c)"])
        tmax = float(row["tmax (deg c)"])
        prcp = float(row["prcp (mm/day)"])

        if (year, day) in dates:
            raise ValueError("Duplicate Daymet date")

        if not (
            all(math.isfinite(v) for v in (tmin, tmax, prcp))
            and -100 < tmin <= tmax < 100
            and prcp >= 0
        ):
            raise ValueError(f"Invalid data: {year}, {day}")

        dates.add((year, day))

        temperatures.append((tmin + tmax) / 2)
        precipitation.append(prcp)

    expected = {
        (year, day)
        for year in YEARS
        for day in range(1, 366)
    }

    if dates != expected:
        raise ValueError(
            f"Incomplete data: {len(dates)}/{len(expected)}"
        )

    return (
        sum(precipitation) / len(YEARS) / 25.4,
        mean(temperatures) * 9 / 5 + 32,
    )

VARIABLES = [
    ("ppt", "ANN-PRCP-NORMAL", "Precipitation (inches)"),
    ("tmean", "ANN-TAVG-NORMAL", "Temperature (F)"),
]


def reference(station, prism_key, noaa_key):

    r = station["noaa"]

    flag = r.get(f"comp_flag_{noaa_key}", "").strip()
    raw = r.get(noaa_key)

    if flag not in ("S", "R"):
        return None

    if raw is None or str(raw).strip() == "":
        return None

    value = float(raw)

    if value <= -9999 or station.get(prism_key) is None:
        return None

    return value


results = []

for s in stations:

    if args.town and s["town"] != args.town:
        continue

    # Only fetch stations with at least one usable reference.
    if not any(
        reference(s, pk, nk) is not None
        for pk, nk, _ in VARIABLES
    ):
        continue

    lat = s["latitude"]
    lon = s["longitude"]

    path = CACHE / (
        f"noaa_{s['id']}_{lat:.8f}_{lon:.8f}_1991-2020.csv"
    )

    print(
        f"{s['town']:14s} {s['name']:30s}",
        end=" ",
        flush=True,
    )

    if path.exists():

        text = path.read_text(encoding="utf-8")
        print("Cached", flush=True)

    else:

        print("Fetching...", flush=True)

        response = requests.get(
            URL,
            params={
                "lat": lat,
                "lon": lon,
                "vars": "prcp,tmin,tmax",
                "start": "1991-01-01",
                "end": "2020-12-31",
            },
            timeout=180,
        )

        response.raise_for_status()
        text = response.text

        # Validate before caching.
        calculate(text)

        tmp = path.with_suffix(".tmp")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(path)

    daymet_ppt, daymet_temp = calculate(text)

    results.append({
        **s,
        "daymet_ppt": daymet_ppt,
        "daymet_tmean": daymet_temp,
    })


for prism_key, noaa_key, label in VARIABLES:

    print(f"\n{label}")

    print(
        f"{'Town':14s} {'Station':12s}"
        f" {'NOAA':>8s} {'PRISM':>8s} {'Daymet':>8s}"
        f" {'PR error':>9s} {'DM error':>9s}"
        f" {'Flag':>5s}"
    )

    prism_errors = []
    daymet_errors = []

    for s in results:

        observed = reference(s, prism_key, noaa_key)

        if observed is None:
            continue

        prism_value = s[prism_key]
        daymet_value = s[f"daymet_{prism_key}"]

        prism_error = prism_value - observed
        daymet_error = daymet_value - observed

        prism_errors.append(prism_error)
        daymet_errors.append(daymet_error)

        flag = s["noaa"][f"comp_flag_{noaa_key}"]

        print(
            f"{s['town']:14s} {s['id']:12s}"
            f" {observed:8.2f}"
            f" {prism_value:8.2f}"
            f" {daymet_value:8.2f}"
            f" {prism_error:+9.2f}"
            f" {daymet_error:+9.2f}"
            f" {flag:>5s}"
        )

    if prism_errors:

        print(f"\nMatched S/R references: {len(prism_errors)}")

        print(f"{'Source':12s} {'Bias':>10s} {'MAE':>10s}")

        for name, errors in [
            ("PRISM", prism_errors),
            ("Daymet", daymet_errors),
        ]:
            print(
                f"{name:12s}"
                f" {mean(errors):+10.3f}"
                f" {mean(map(abs, errors)):10.3f}"
            )


suffix = (
    f"_{args.town.lower()}"
    if args.town
    else ""
)

path = CACHE / (
    f"us_test_noaa_comparison_1991-2020{suffix}.json"
)

path.write_text(
    json.dumps(results, indent=2),
    encoding="utf-8",
)

print(f"\nResults: {path}")
print(f"Cache: {CACHE}")