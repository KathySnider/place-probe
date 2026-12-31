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

prism = json.loads(
    (CACHE_ROOT / "prism" /
     "us_test_location_comparison_1991-2020.json")
    .read_text(encoding="utf-8")
)["results"]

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


print(
    f"{'Town':14s} {'PRISM in':>9s} {'Daymet in':>10s}"
    f" {'Diff in':>9s} {'PRISM F':>9s}"
    f" {'Daymet F':>9s} {'Diff F':>9s}",
    flush=True,
)

for place in PLACES:

    if args.town and place.name != args.town:
        continue

    records = prism[place.name]

    location = records["ppt"]["population"]

    lat = location["latitude"]
    lon = location["longitude"]

    path = CACHE / (
        f"{place.geoid}_{lat:.8f}_{lon:.8f}_1991-2020.csv"
    )

    if path.exists():
        text = path.read_text(encoding="utf-8")
    else:
        print(f"Fetching {place.name}...", flush=True)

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

        path.write_text(text, encoding="utf-8")

    daymet_ppt, daymet_temp = calculate(text)

    prism_ppt = records["ppt"]["population"]["value"] / 25.4

    prism_temp = (
        records["tmean"]["population"]["value"] * 9 / 5 + 32
    )

    print(
        f"{place.name:14s}"
        f" {prism_ppt:9.2f}"
        f" {daymet_ppt:10.2f}"
        f" {daymet_ppt - prism_ppt:+9.2f}"
        f" {prism_temp:9.2f}"
        f" {daymet_temp:9.2f}"
        f" {daymet_temp - prism_temp:+9.2f}",
        flush=True,
    )

print(f"\nCache: {CACHE}")
