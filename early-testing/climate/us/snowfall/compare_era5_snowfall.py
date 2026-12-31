import calendar
import json
import sys
from pathlib import Path
from statistics import mean

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from common.paths import CACHE_ROOT
from climate.snowfall.snow_model import estimate_snowfall

STATION = "USW00014914"
YEAR = 2020
MONTH = 1
DAYS = calendar.monthrange(YEAR, MONTH)[1]

result = json.loads(
    (CACHE_ROOT / "era5" /
     f"{STATION}_{YEAR}{MONTH:02d}_hourly_snow_inputs.json")
    .read_text(encoding="utf-8")
)

h = result["hourly"]

assert len(h["time"]) >= DAYS * 24 + 1

# Retrieve actual GHCN observations.

path = CACHE_ROOT / "noaa" / f"{STATION}.dly"

if not path.exists():

    print("Fetching GHCN observations...", flush=True)

    response = requests.get(
        "https://www.ncei.noaa.gov/pub/data/ghcn/daily/all/"
        + path.name,
        timeout=120,
    )

    response.raise_for_status()

    tmp = path.with_suffix(".part")
    tmp.write_bytes(response.content)
    tmp.replace(path)

observed = {"SNOW": {}, "PRCP": {}}

for line in path.read_text(encoding="ascii").splitlines():

    if line[11:17] != f"{YEAR}{MONTH:02d}":
        continue

    element = line[17:21]

    if element not in observed:
        continue

    for day in range(1, DAYS + 1):

        offset = 21 + (day - 1) * 8

        value = int(line[offset:offset + 5])
        mflag = line[offset + 5]
        qflag = line[offset + 6]

        if value < 0 or qflag.strip() or mflag == "P":
            continue

        observed[element][day] = (
            value / 10 if element == "PRCP"
            else value
        )


# Calculate snowfall from identical ERA5 inputs.

results = {}

for day in range(1, DAYS + 1):

    start = (day - 1) * 24
    end = start + 24

    # Instantaneous atmospheric samples at hour start.
    temp = h["temperature_2m"][start:end]
    rh = h["relative_humidity_2m"][start:end]
    wind = h["wind_speed_10m"][start:end]
    pressure = h["surface_pressure"][start:end]

    # Accumulations labeled at hour end.
    pr = h["precipitation"][start + 1:end + 1]
    snow = h["snowfall"][start + 1:end + 1]

    if any(
        value is None
        for series in (temp, rh, wind, pressure, pr, snow)
        for value in series
    ):
        print(f"Missing inputs on day {day}")
        continue

    daily = estimate_snowfall(
        sum(pr),
        mean(temp),
        mean(rh) / 100,
        mean(wind),
        mean(pressure),
        rh_reference="water",
    )

    station_rr = None

    if day in observed["PRCP"]:

        station_rr = estimate_snowfall(
            observed["PRCP"][day],
            mean(temp),
            mean(rh) / 100,
            mean(wind),
            mean(pressure),
            rh_reference="water",
        )


    hourly_snow = 0
    hourly_swe = 0

    for i in range(24):

        estimate = estimate_snowfall(
            pr[i],
            temp[i],
            rh[i] / 100,
            wind[i],
            pressure[i],
            rh_reference="water",
        )

        hourly_snow += estimate["snow_mm"]
        hourly_swe += estimate["swe_mm"]

    results[day] = {
        "precip": sum(pr),
        "era5_snow": sum(snow) * 10,
        "daily_snow": daily["snow_mm"],
        "hourly_snow": hourly_snow,
        "daily_swe": daily["swe_mm"],
        "hourly_swe": hourly_swe,
        "station_rr_snow": (
            station_rr["snow_mm"]
            if station_rr is not None else None
        ),
    }


def inches(mm):
    return mm / 25.4


print(f"\nFargo - {YEAR}-{MONTH:02d}")
print(f"Valid model days: {len(results)}/{DAYS}")

for element, values in observed.items():

    print(
        f"Observed {element}: {len(values)}/{DAYS} days; "
        f"{inches(sum(values.values())):.2f} in"
        + (" (partial)" if len(values) < DAYS else "")
    )

print(
    "ERA5 precipitation:",
    f"{inches(sum(r['precip'] for r in results.values())):.2f} in"
)

matched = sorted(
    set(results)
    & observed["SNOW"].keys()
    & observed["PRCP"].keys()
)

actual = sum(observed["SNOW"][d] for d in matched)

print(f"\nMatched snowfall days: {len(matched)}/{DAYS}")
print(f"Observed snowfall: {inches(actual):.2f} in")

print(
    f"\n{'Method':22s} {'Snow in':>9s}"
    f" {'Bias in':>9s} {'MAE in':>9s}"
)

if matched:

    for name, key in [
        ("ERA5 snowfall", "era5_snow"),
        ("Our daily model", "daily_snow"),
        ("Our hourly model", "hourly_snow"),
        ("Station RR + daily", "station_rr_snow"),
    ]:

        total = sum(results[d][key] for d in matched)

        mae = mean(
            abs(results[d][key] - observed["SNOW"][d])
            for d in matched
        )

        print(
            f"{name:22s}"
            f" {inches(total):9.2f}"
            f" {inches(total - actual):+9.2f}"
            f" {inches(mae):9.3f}"
        )


print("\nDaily comparison (snowfall in inches):")

print(
    f"{'Day':>4s} {'Observed':>9s} {'ERA5':>9s}"
    f" {'Daily':>9s} {'Hourly':>9s}"
)

for day in matched:

    r = results[day]

    print(
        f"{day:4d}"
        f" {inches(observed['SNOW'][day]):9.2f}"
        f" {inches(r['era5_snow']):9.2f}"
        f" {inches(r['daily_snow']):9.2f}"
        f" {inches(r['hourly_snow']):9.2f}"
    )


print("\nJanuary 30 diagnostics:")

print("Observed precip mm:", observed["PRCP"].get(30))
print("ERA5 precip mm:", results[30]["precip"])
print("Station RR snow mm:", results[30]["station_rr_snow"])