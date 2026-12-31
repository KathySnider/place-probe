import argparse
import calendar
import json
import os
import sys
import requests

from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from common.paths import FROST_CACHE

YEAR = 2020
STATION = "SN90450"

URL = "https://frost.met.no/observations/v0.jsonld"
AUTH = (os.environ["FROST_CLIENT_ID"], "")

ELEMENTS = [
    "air_temperature",
    "sum(precipitation_amount PT1H)",
]

CACHE = FROST_CACHE / "hourly_precip_temp"
CACHE.mkdir(parents=True, exist_ok=True)

parser = argparse.ArgumentParser()
parser.add_argument(
    "--months", type=int, choices=range(1, 13), default=1
)
args = parser.parse_args()

annual_counts = Counter()
annual_quality = Counter()
annual_expected = 0

for month in range(1, args.months + 1):

    days = calendar.monthrange(YEAR, month)[1]

    start = datetime(
        YEAR, month, 1, 6, tzinfo=timezone.utc
    ) - timedelta(days=1)

    end = start + timedelta(days=days)

    interval = (
        start.strftime("%Y-%m-%dT%H:%M:%SZ")
        + "/"
        + (end + timedelta(hours=1)).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        )
    )
    
    path = CACHE / f"{STATION}_{YEAR}-{month:02d}.json"

    print(f"\n{YEAR}-{month:02d}")
    print(f"  Interval: {interval}")

    if path.exists():
        payload = json.loads(path.read_text(encoding="utf-8"))
        print("  Cached")

    else:
        response = requests.get(
            URL,
            params={
                "sources": STATION + ":0",
                "elements": ",".join(ELEMENTS),
                "referencetime": interval,
                "timeoffsets": "PT0H",
                "timeresolutions": "PT1H",
            },
            auth=AUTH,
            timeout=120,
        )

        response.raise_for_status()
        payload = response.json()

        # Save the complete original response.
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(response.content)
        tmp.replace(path)

        print("  Fetched")

    counts = Counter()
    quality = Counter()
    seen = Counter()

    for record in payload["data"]:
        timestamp = datetime.fromisoformat(
            record["referenceTime"]
        )

        if not start <= timestamp <= end:
            raise ValueError(f"Unexpected timestamp: {timestamp}")

        for obs in record["observations"]:
            element = obs["elementId"]

            if element == "air_temperature" and timestamp == end:
                continue

            if (
                element == "sum(precipitation_amount PT1H)"
                and timestamp == start
            ):
                continue

            counts[element] += 1
            quality[(element, obs.get("qualityCode"))] += 1
            seen[(timestamp, element)] += 1


    expected = days * 24
    annual_expected += expected

    for element in ELEMENTS:
        unique = sum(
            1 for timestamp, e in seen if e == element
        )

        print(
            f"  {element}: {unique}/{expected} unique hours"
        )

        annual_counts[element] += unique

    duplicates = sum(n - 1 for n in seen.values())

    if duplicates:
        print(f"  WARNING: {duplicates} duplicate observations")

    annual_quality.update(quality)

print("\nCompleteness (unique hourly records):")

for element in ELEMENTS:
    print(
        f"  {element}: "
        f"{annual_counts[element]}/{annual_expected}"
    )

print("\nQuality codes:")

for (element, code), count in annual_quality.items():
    print(f"  {element}: code {code}: {count}")

print(f"\nCache: {CACHE}")