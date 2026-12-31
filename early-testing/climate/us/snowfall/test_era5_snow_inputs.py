import json
import sys
from pathlib import Path
from statistics import mean

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from common.paths import CACHE_ROOT
from climate.snowfall.snow_model import estimate_snowfall

CACHE = CACHE_ROOT / "era5"
CACHE.mkdir(parents=True, exist_ok=True)

data = json.loads(
    (CACHE_ROOT / "prism" /
     "us_test_snow_station_climate_january.json")
    .read_text(encoding="utf-8")
)["results"]

STATION = "USW00014914"

station = next(
    s for s in data["Fargo"]["stations"]
    if s["station_id"] == STATION
)

VARIABLES = [
    "temperature_2m",
    "relative_humidity_2m",
    "surface_pressure",
    "wind_speed_10m",
    "precipitation",
    "snowfall",
]

path = CACHE / f"{STATION}_202001_hourly_snow_inputs_12utc.json"

if path.exists():

    result = json.loads(path.read_text(encoding="utf-8"))
    print("Cached")

else:

    response = requests.get(
        "https://archive-api.open-meteo.com/v1/archive",
        params={
            "latitude": station["latitude"],
            "longitude": station["longitude"],
            "elevation": round(
                station["elevation_ft"] * 0.3048, 1
            ),
            "start_date": "2019-12-31",
            "end_date": "2020-02-01",
            "hourly": ",".join(VARIABLES),
            "models": "era5",
            "timezone": "GMT",
            "wind_speed_unit": "ms",
            "temperature_unit": "celsius",
            "precipitation_unit": "mm",
        },
        timeout=180,
    )

    if not response.ok:
        print(response.text)

    response.raise_for_status()
    result = response.json()

    tmp = path.with_suffix(".part")

    tmp.write_text(
        json.dumps(result),
        encoding="utf-8",
    )

    tmp.replace(path)

    print("Fetched")

hourly = result["hourly"]

print(f"\nStation: {STATION}")
print(f"Requested location: "
      f"{station['latitude']}, {station['longitude']}")
print(f"Returned location: "
      f"{result['latitude']}, {result['longitude']}")
print(f"Returned elevation: {result['elevation']} m")

print(f"\nHourly records: {len(hourly['time'])}")
print("First:", hourly["time"][0])
print("Last: ", hourly["time"][-1])

print("\nInput statistics:")

for var in VARIABLES:

    values = [v for v in hourly[var] if v is not None]

    print(
        f"{var:24s}"
        f" {len(values):4d}/{len(hourly['time'])}"
        f" min={min(values):8.2f}"
        f" mean={mean(values):8.2f}"
        f" max={max(values):8.2f}"
        f" {result['hourly_units'][var]}"
    )

print(f"\nCache: {path}")