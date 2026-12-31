import csv
import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from statistics import mean

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from common.paths import CACHE_ROOT
from climate.snowfall.snow_model import estimate_snowfall

STATION = "USW00014914"

# Read PRISM daily precipitation.

path = CACHE_ROOT / "prism" / (
    "PRISM_ppt_Unlikely_to_change_800m_"
    "20200101_20200131_46.9253_-96.8111.csv"
)

lines = path.read_text(encoding="utf-8-sig").splitlines()

start = next(
    i for i, line in enumerate(lines)
    if line.startswith("Date,")
)

prism = {
    date.fromisoformat(row["Date"]): float(row["ppt (mm)"])
    for row in csv.DictReader(lines[start:])
}

assert len(prism) == 31

# Read ERA5 hourly atmospheric inputs.

path = CACHE_ROOT / "era5" / (
    f"{STATION}_202001_hourly_snow_inputs_12utc.json"
)

h = json.loads(
    path.read_text(encoding="utf-8")
)["hourly"]

index = {
    datetime.fromisoformat(t): i
    for i, t in enumerate(h["time"])
}

# Read GHCN reference observations.

observed = {"SNOW": {}, "PRCP": {}}

for line in (
    CACHE_ROOT / "noaa" / f"{STATION}.dly"
).read_text(encoding="ascii").splitlines():

    if line[11:17] != "202001":
        continue

    element = line[17:21]

    if element not in observed:
        continue

    for day in range(1, 32):

        offset = 21 + (day - 1) * 8

        value = int(line[offset:offset + 5])
        mflag = line[offset + 5]
        qflag = line[offset + 6]

        if value < 0 or qflag.strip() or mflag == "P":
            continue

        observed[element][date(2020, 1, day)] = (
            value / 10 if element == "PRCP"
            else value
        )


# Use PRISM's 12 UTC ending date convention.

results = {}

for day in sorted(prism):

    end_time = datetime(
        day.year, day.month, day.day, 12
    )

    start_time = end_time - timedelta(hours=24)

    start = index[start_time]
    end = index[end_time]

    assert end - start == 24

    if day not in observed["PRCP"]:
        continue

    temp = mean(h["temperature_2m"][start:end])
    rh = mean(h["relative_humidity_2m"][start:end]) / 100
    wind = mean(h["wind_speed_10m"][start:end])
    pressure = mean(h["surface_pressure"][start:end])

    # Precipitation is labeled at the end of the hour.
    era_rr = sum(h["precipitation"][start + 1:end + 1])
    era_snow = sum(h["snowfall"][start + 1:end + 1]) * 10

    results[day] = {
        "era_rr": era_rr,
        "prism_rr": prism[day],
        "station_rr": observed["PRCP"][day],
        "era_snow": era_snow,
    }

    for key, rr in [
        ("era_model", era_rr),
        ("prism_model", prism[day]),
        ("station_model", observed["PRCP"][day]),
    ]:

        estimate = estimate_snowfall(
            rr, temp, rh, wind, pressure,
            rh_reference="water",
        )

        results[day][key] = estimate["snow_mm"]


def inches(mm):
    return mm / 25.4


matched = sorted(
    results.keys() & observed["SNOW"].keys()
)

print(f"Fargo - January 2020")
print(f"Daily interval: 12 UTC to 12 UTC")
print(f"Matched days: {len(matched)}/31")

print("\nPrecipitation totals:")

for name, key in [
    ("Observed", "station_rr"),
    ("ERA5", "era_rr"),
    ("PRISM", "prism_rr"),
]:

    total = sum(results[d][key] for d in matched)

    print(f"  {name:12s}: {inches(total):.2f} in")


actual = sum(observed["SNOW"][d] for d in matched)

print(f"\nObserved snowfall: {inches(actual):.2f} in")

print(
    f"{'Method':24s} {'Snow in':>9s}"
    f" {'Bias in':>9s} {'MAE in':>9s}"
)

for name, key in [
    ("ERA5 snowfall", "era_snow"),
    ("ERA5 RR + model", "era_model"),
    ("PRISM RR + model", "prism_model"),
    ("Station RR + model", "station_model"),
]:

    total = sum(results[d][key] for d in matched)

    mae = mean(
        abs(results[d][key] - observed["SNOW"][d])
        for d in matched
    )

    print(
        f"{name:24s}"
        f" {inches(total):9.2f}"
        f" {inches(total - actual):+9.2f}"
        f" {inches(mae):9.3f}"
    )


print("\nDaily precipitation comparison (mm):")

print(
    f"{'Date':12s} {'Station':>9s}"
    f" {'ERA5':>9s} {'PRISM':>9s}"
)

for day in matched:

    r = results[day]

    print(
        f"{str(day):12s}"
        f" {r['station_rr']:9.2f}"
        f" {r['era_rr']:9.2f}"
        f" {r['prism_rr']:9.2f}"
    )