import json
import math
import os
import sys
import requests

from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from common.paths import FROST_CACHE

URL = "https://frost.met.no/observations/v0.jsonld"

RR = "sum(precipitation_amount PT1H)"
TG = "air_temperature"

response = requests.get(
    URL,
    params={
        "sources": "SN90450:0",
        "elements": f"{RR},{TG}",
        "referencetime": (
            "2020-01-20T06:00:00Z/"
            "2020-01-28T07:00:00Z"
        ),
        "timeoffsets": "PT0H",
        "timeresolutions": "PT1H",
    },
    auth=(os.environ["FROST_CLIENT_ID"], ""),
    timeout=60,
)

response.raise_for_status()

hourly = {}
temperatures = {}

for record in response.json()["data"]:

    timestamp = datetime.fromisoformat(
        record["referenceTime"]
    )

    for obs in record["observations"]:

        value = float(obs["value"])

        if not math.isfinite(value):
            continue

        element = obs["elementId"]

        if element == RR:
            if obs["unit"] != "mm":
                raise ValueError(obs["unit"])

            if timestamp in hourly:
                raise ValueError(f"Duplicate RR: {timestamp}")

            hourly[timestamp] = value

        elif element == TG:
            if obs["unit"] != "degC":
                raise ValueError(obs["unit"])

            if timestamp in temperatures:
                raise ValueError(f"Duplicate TG: {timestamp}")

            temperatures[timestamp] = value

print(f"Hourly precipitation records: {len(hourly)}")
print(f"Hourly temperature records: {len(temperatures)}")

# Read our already cached daily precipitation observations.
path = (
    FROST_CACHE / "daily_snow_comparison"
    / "SN90450_2020_precipitation.json"
)

payload = json.loads(path.read_text(encoding="utf-8"))

daily = {}

for record in payload["data"]:
    day = record["referenceTime"][:10]

    for obs in record["observations"]:
        if obs["elementId"] == "sum(precipitation_amount P1D)":
            daily[day] = float(obs["value"])


def window_total(start, end, ending):

    values = [
        value for timestamp, value in hourly.items()
        if (
            start < timestamp <= end
            if ending
            else start <= timestamp < end
        )
    ]

    if len(values) != 24 or any(v < 0 for v in values):
        return "Incomplete"

    return f"{sum(values):.2f}"


print("\nPrecipitation totals (mm)")
print(
    f"{'Date':12s} {'Daily':>8s}"
    f" {'Start label':>12s} {'End label':>12s}"
)

for day in range(21, 29):

    end = datetime(
        2020, 1, day, 6, tzinfo=timezone.utc
    )

    start = end - timedelta(days=1)

    key = end.date().isoformat()

    print(
        f"{key:12s} {daily[key]:8.2f}"
        f" {window_total(start, end, False):>12s}"
        f" {window_total(start, end, True):>12s}"
    )