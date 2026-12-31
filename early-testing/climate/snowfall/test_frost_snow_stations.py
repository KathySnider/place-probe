import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from common.paths import FROST_CACHE

import os
import json
import time
import requests

CLIENT_ID = os.environ["FROST_CLIENT_ID"]

URL = (
    "https://frost.met.no/observations/"
    "availableTimeSeries/v0.jsonld"
)

ELEMENT = "over_time(thickness_of_snowfall_amount P1D)"

start = time.perf_counter()

print("Fetching fresh snowfall station inventory...",
      flush=True)

response = requests.get(
    URL,
    params={"elements": ELEMENT},
    auth=(CLIENT_ID, ""),
    timeout=60
)

print(f"HTTP status: {response.status_code}")

if not response.ok:
    print(response.text)
    response.raise_for_status()

payload = response.json()
series = payload["data"]

print(f"Time series returned: {len(series)}")

stations = {
    s["sourceId"].split(":")[0]
    for s in series
}

print(f"Unique stations: {len(stations)}")

def spans_period(s, first, last):
    begin = (s.get("validFrom") or "")[:10]
    end = (s.get("validTo") or "9999-12-31")[:10]

    return bool(begin) and begin <= first and end >= last

for first, last in [
    ("1981-01-01", "2010-12-31"),
    ("1991-01-01", "2020-12-31")
]:
    candidates = [
        s for s in series
        if spans_period(s, first, last)
    ]

    unique = {
        s["sourceId"].split(":")[0]
        for s in candidates
    }

    print(f"\nReference period: {first} to {last}")
    print(f"Candidate stations: {len(unique)}")

    for s in candidates[:20]:
        print(
            s["sourceId"],
            s.get("validFrom"),
            s.get("validTo", "present"),
            s.get("timeResolution"),
            s.get("timeOffset")
        )

print("\n25 oldest time series:")

for s in sorted(
    series,
    key=lambda s: s.get("validFrom") or "9999"
)[:25]:
    print(
        s["sourceId"],
        s.get("validFrom"),
        s.get("validTo", "present"),
        s.get("timeResolution"),
        s.get("timeOffset")
    )

with open(
    FROST_CACHE / "frost_snow_stations.json", "w", encoding="utf-8"
) as f:
    json.dump(payload, f, indent=2, ensure_ascii=False)

print("\nInventory saved: frost_snow_stations.json")
print(f"Elapsed: {time.perf_counter() - start:.2f} sec")