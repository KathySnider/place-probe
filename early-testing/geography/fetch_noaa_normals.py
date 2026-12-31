import argparse
import json
import requests
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.paths import CACHE_ROOT

CACHE = CACHE_ROOT / "noaa"

URL = "https://www.ncei.noaa.gov/access/services/data/v1"

VARIABLES = [
    "ANN-TAVG-NORMAL",
    "ANN-PRCP-NORMAL",
    "ANN-SNOW-NORMAL",
]

parser = argparse.ArgumentParser()
parser.add_argument("--town")
args = parser.parse_args()

nearby = json.loads(
    (CACHE / "us_test_nearby_stations.json")
    .read_text(encoding="utf-8")
)


def display(record, variable):

    value = record.get(variable)
    flag = record.get(f"comp_flag_{variable}", "").strip()
    years = record.get(f"years_{variable}", "").strip()

    if value is None or str(value).strip() == "":
        return "--"

    try:
        number = float(value)
    except (TypeError, ValueError):
        return "--"

    if number <= -9999:
        return "--"

    if variable != "ANN-TAVG-NORMAL" and number < 0:
        return "--"

    return f"{number:.2f} {flag}/{years}"


for town, candidates in nearby.items():

    if args.town and town.lower() != args.town.lower():
        continue

    print(f"\n{town}")

    ids = [s["id"] for s in candidates]

    path = CACHE / (
        f"{town.lower()}_nearby_normals_1991-2020.json"
    )

    if path.exists():

        data = json.loads(
            path.read_text(encoding="utf-8")
        )

        print("Cached")

    else:

        response = requests.get(
            URL,
            params={
                "dataset": "normals-annualseasonal-1991-2020",
                "stations": ",".join(ids),
                "dataTypes": ",".join(VARIABLES),
                "format": "json",
                "units": "standard",
                "includeAttributes": "true",
                "includeStationName": "true",
                "includeStationLocation": "true",
            },
            timeout=120,
        )

        if not response.ok:
            print(response.text[:2000])

        response.raise_for_status()
        data = response.json()

        if not isinstance(data, list):
            raise ValueError("Unexpected response format")

        tmp = path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(data, indent=2),
            encoding="utf-8",
        )
        tmp.replace(path)

        print("Fetched")

    records = {r["STATION"]: r for r in data}

    print(f"Stations returned: {len(records)}/{len(ids)}")

    print(
        f"{'Station ID':12s} {'Name':30s}"
        f" {'Dist km':>8s} {'Diff ft':>8s}"
        f" {'Temp F':>15s} {'Precip in':>15s}"
        f" {'Snow in':>15s}"
    )

    for s in candidates:

        record = records.get(s["id"], {})

        diff = s["elevation_difference_ft"]
        diff_text = f"{diff:+.0f}" if diff is not None else "N/A"

        print(
            f"{s['id']:12s} {s['name']:30s}"
            f" {s['distance_km']:8.2f}"
            f" {diff_text:>8s}"
            f" {display(record, VARIABLES[0]):>15s}"
            f" {display(record, VARIABLES[1]):>15s}"
            f" {display(record, VARIABLES[2]):>15s}"
        )

print(f"\nCache: {CACHE}")