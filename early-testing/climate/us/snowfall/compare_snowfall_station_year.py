import argparse
import csv
import json
import math
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from statistics import mean

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from common.paths import CACHE_ROOT
from climate.snowfall.snow_model import estimate_snowfall

parser = argparse.ArgumentParser()
parser.add_argument("--station", default="USW00014914")
parser.add_argument("--year", type=int, default=2020)
args = parser.parse_args()

STATION = args.station
YEAR = args.year

START = date(YEAR, 1, 1)
END = date(YEAR + 1, 1, 1)
DAYS = (END - START).days

DATES = [
    START + timedelta(days=i)
    for i in range(DAYS)
]

PRISM = CACHE_ROOT / "prism"
ERA5 = CACHE_ROOT / "era5"
NOAA = CACHE_ROOT / "noaa"

inventory = json.loads(
    (PRISM / "us_test_snow_station_climate_january.json")
    .read_text(encoding="utf-8")
)["results"]

stations = {
    s["station_id"]: s
    for town in inventory.values()
    for s in town["stations"]
}

station = stations[STATION]

print(station["name"])
print(f"Station: {STATION}")
print(f"Coordinates: {station['latitude']}, {station['longitude']}")
print(f"Year: {YEAR}; expected days: {DAYS}")


# Find and validate the PRISM CSV.

def load_prism():

    pattern = (
        f"PRISM_ppt*800m*"
        f"{YEAR}0101_{YEAR}1231_*.csv"
    )

    for path in PRISM.glob(pattern):

        lines = path.read_text(
            encoding="utf-8-sig"
        ).splitlines()

        header = next(
            i for i, line in enumerate(lines)
            if line.startswith("Date,")
        )

        metadata = "\n".join(lines[:header])

        match = re.search(
            r"Lat:\s*([-.\d]+)\s+Lon:\s*([-.\d]+)",
            metadata,
        )

        if not match:
            continue

        lat, lon = map(float, match.groups())

        if (
            abs(lat - station["latitude"]) > 0.0001
            or abs(lon - station["longitude"]) > 0.0001
        ):
            continue

        if (
            "Spatial resolution: 800m" not in metadata
            or "Grid Cell Interpolation: Off" not in metadata
            or "ending at 1200 UTC" not in metadata
        ):
            raise ValueError(f"Unexpected PRISM metadata: {path}")

        values = {}

        for row in csv.DictReader(lines[header:]):

            day = date.fromisoformat(row["Date"])
            value = float(row["ppt (mm)"])

            if day in values:
                raise ValueError(f"Duplicate PRISM date: {day}")

            if not math.isfinite(value) or value < 0:
                raise ValueError(f"Invalid precipitation: {day}")

            values[day] = value

        if set(values) != set(DATES):
            raise ValueError("Incorrect PRISM date coverage")

        print(f"PRISM: {path.name}")
        return values

    raise FileNotFoundError(
        "No matching annual PRISM CSV for this station"
    )


prism = load_prism()


# Fetch or load ERA5 atmospheric inputs.

VARIABLES = [
    "temperature_2m",
    "relative_humidity_2m",
    "surface_pressure",
    "wind_speed_10m",
    "precipitation",
    "snowfall",
]

path = ERA5 / (
    f"{STATION}_{YEAR}_hourly_snow_inputs_12utc.json"
)

if path.exists():

    weather = json.loads(path.read_text(encoding="utf-8"))
    print("ERA5: cached")

else:

    print("ERA5: fetching...", flush=True)

    response = requests.get(
        "https://archive-api.open-meteo.com/v1/archive",
        params={
            "latitude": station["latitude"],
            "longitude": station["longitude"],
            "elevation": round(
                station["elevation_ft"] * 0.3048, 1
            ),
            "start_date": str(START - timedelta(days=1)),
            "end_date": str(END - timedelta(days=1)),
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
    weather = response.json()

    tmp = path.with_suffix(".part")

    tmp.write_text(
        json.dumps(weather),
        encoding="utf-8",
    )

    tmp.replace(path)

h = weather["hourly"]

units = {
    "temperature_2m": "°C",
    "relative_humidity_2m": "%",
    "surface_pressure": "hPa",
    "wind_speed_10m": "m/s",
    "precipitation": "mm",
    "snowfall": "cm",
}

for var, unit in units.items():

    if weather["hourly_units"][var] != unit:
        raise ValueError(f"Unexpected units for {var}")

    assert len(h[var]) == len(h["time"])

index = {
    datetime.fromisoformat(t): i
    for i, t in enumerate(h["time"])
}

assert len(index) == len(h["time"])

print(f"ERA5 hourly records: {len(index)}")


# Fetch or load GHCN observations.

path = NOAA / f"{STATION}.dly"

if not path.exists():

    print("GHCN: fetching...", flush=True)

    response = requests.get(
        "https://www.ncei.noaa.gov/pub/data/ghcn/daily/all/"
        + path.name,
        timeout=120,
    )

    response.raise_for_status()

    tmp = path.with_suffix(".part")
    tmp.write_bytes(response.content)
    tmp.replace(path)

observed = {
    "PRCP": {},
    "SNOW": {},
    "TMIN": {},
    "TMAX": {},
}

for line in path.read_text(encoding="ascii").splitlines():

    if int(line[11:15]) != YEAR:
        continue

    element = line[17:21]

    if element not in observed:
        continue

    month = int(line[15:17])

    for day in DATES:

        if day.month != month:
            continue

        offset = 21 + (day.day - 1) * 8

        value = int(line[offset:offset + 5])
        mflag = line[offset + 5]
        qflag = line[offset + 6]

        if value == -9999 or qflag.strip() or mflag == "P":
            continue

        if element in ("PRCP", "SNOW") and value < 0:
            continue

        observed[element][day] = (
            value / 10
            if element in ("PRCP", "TMIN", "TMAX")
            else value
        )


for name, values in observed.items():
    print(f"GHCN {name}: {len(values)}/{DAYS} days")


# Model daily snowfall using identical atmospheric inputs.

results = {}

for day in DATES:

    end_time = datetime(
        day.year, day.month, day.day, 12
    )

    start_time = end_time - timedelta(hours=24)

    start = index[start_time]
    end = index[end_time]

    assert end - start == 24

    atmosphere = [
        h[var][start:end]
        for var in VARIABLES[:4]
    ]

    rain = h["precipitation"][start + 1:end + 1]
    snow = h["snowfall"][start + 1:end + 1]

    if any(
        v is None or not math.isfinite(v)
        for series in atmosphere + [rain, snow]
        for v in series
    ):
        continue

    temp, rh, pressure, wind = map(mean, atmosphere)

    results[day] = {
        "era_rr": sum(rain),
        "prism_rr": prism[day],
        "era_snow": sum(snow) * 10,
        "temp_c": temp,
        "rh": rh,
        "wind": wind,
    }
    
    sources = [
        ("era_model", sum(rain)),
        ("prism_model", prism[day]),
    ]

    if day in observed["PRCP"]:
        sources.append(
            ("station_model", observed["PRCP"][day])
        )

    for name, rr in sources:

        estimate = estimate_snowfall(
            rr, temp, rh / 100, wind, pressure,
            rh_reference="water",
        )

        results[day][name] = estimate["snow_mm"]
        results[day][name + "_swe"] = estimate["swe_mm"]


def inches(mm):
    return mm / 25.4


matched = sorted(
    results.keys()
    & observed["PRCP"].keys()
    & observed["SNOW"].keys()
)

print(f"\nValid model days: {len(results)}/{DAYS}")
print(f"Matched reference days: {len(matched)}/{DAYS}")

if not matched:
    raise ValueError("No matched reference dates")

print("\nPrecipitation on matched dates (inches):")

print(
    "Observed:",
    f"{inches(sum(observed['PRCP'][d] for d in matched)):.2f}"
)

for name, key in [
    ("ERA5", "era_rr"),
    ("PRISM", "prism_rr"),
]:

    print(
        f"{name}:",
        f"{inches(sum(results[d][key] for d in matched)):.2f}"
    )


actual = sum(observed["SNOW"][d] for d in matched)

print(f"\nObserved snowfall: {inches(actual):.2f} in")

if len(matched) != DAYS:
    print("WARNING: Partial-year comparison")


METHODS = [
    ("ERA5 snowfall", "era_snow"),
    ("ERA5 RR + model", "era_model"),
    ("PRISM RR + model", "prism_model"),
    ("Station RR + model", "station_model"),
]

print(
    f"\n{'Method':24s} {'Snow in':>9s}"
    f" {'Bias in':>9s} {'MAE in':>9s}"
)

for name, key in METHODS:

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


print("\nMonthly snowfall (inches; identical matched dates):")

print(
    f"{'Month':>5s} {'Days':>5s}"
    f" {'Observed':>9s} {'ERA5':>9s}"
    f" {'ERA model':>10s} {'PRISM':>9s}"
    f" {'Station':>9s}"
)

for month in range(1, 13):

    dates = [d for d in matched if d.month == month]

    if not dates:
        print(f"{month:5d} {0:5d} N/A")
        continue

    actual = sum(observed["SNOW"][d] for d in dates)

    totals = [
        inches(sum(results[d][key] for d in dates))
        for _, key in METHODS
    ]

    print(
        f"{month:5d} {len(dates):5d}"
        f" {inches(actual):9.2f}"
        f" {totals[0]:9.2f}"
        f" {totals[1]:10.2f}"
        f" {totals[2]:9.2f}"
        f" {totals[3]:9.2f}"
    )

print("\nMonthly temperature and snow-phase diagnostics")

print(
    f"{'Month':>5s} {'Days':>5s}"
    f" {'Obs C':>7s} {'ERA C':>7s}"
    f" {'RR in':>7s} {'SWE in':>8s}"
    f" {'Obs snow':>9s} {'Model snow':>10s}"
)

for month in range(1, 13):

    dates = [
        d for d in matched
        if d.month == month
        and d in observed["TMIN"]
        and d in observed["TMAX"]
    ]

    if not dates:
        continue

    obs_temp = mean(
        (observed["TMIN"][d] + observed["TMAX"][d]) / 2
        for d in dates
    )

    era_temps = []

    for day in dates:

        end_time = datetime(
            day.year, day.month, day.day, 12
        )

        start_time = end_time - timedelta(hours=24)

        start = index[start_time]
        end = index[end_time]

        era_temps.append(
            mean(h["temperature_2m"][start:end])
        )

    rr = sum(observed["PRCP"][d] for d in dates)
    swe = sum(results[d]["station_model_swe"] for d in dates)
    actual = sum(observed["SNOW"][d] for d in dates)
    modeled = sum(results[d]["station_model"] for d in dates)

    print(
        f"{month:5d} {len(dates):5d}"
        f" {obs_temp:7.2f}"
        f" {mean(era_temps):7.2f}"
        f" {inches(rr):7.2f}"
        f" {inches(swe):8.2f}"
        f" {inches(actual):9.2f}"
        f" {inches(modeled):10.2f}"
    )

print("\nFixed SLR sensitivity using modeled SWE:")
print(
    f"{'Precip source':15s} {'SLR':>6s}"
    f" {'Snow in':>10s} {'Bias %':>9s}"
    f" {'MAE in':>10s}"
)

actual = sum(observed["SNOW"][d] for d in matched)

for source, key in [
    ("ERA5", "era_model_swe"),
    ("PRISM", "prism_model_swe"),
    ("Station", "station_model_swe"),
]:

    for ratio in (7, 10, 15, 20):

        estimates = {
            d: results[d][key] * ratio
            for d in matched
        }

        total = sum(estimates.values())

        bias = (
            100 * (total - actual) / actual
            if actual > 0 else float("nan")
        )

        mae = mean(
            abs(estimates[d] - observed["SNOW"][d])
            for d in matched
        )

        print(
            f"{source:15s} {ratio:6d}"
            f" {inches(total):10.2f}"
            f" {bias:+9.1f}"
            f" {inches(mae):10.3f}"
        )

    print()


    historical = json.loads(
    (NOAA / "us_test_historical_slr_1991-2019.json")
    .read_text(encoding="utf-8")
)["results"]

ratio = historical[STATION]["weighted_slr"]

print(f"\nHistorical SLR validation: {ratio:.2f}:1")
print(f"Training: 1991-2019; validation: {YEAR}")

actual = sum(observed["SNOW"][d] for d in matched)

print(f"Observed snowfall: {inches(actual):.2f} in")

print(
    f"{'Precip source':15s} {'Snow in':>10s}"
    f" {'Bias %':>9s} {'MAE in':>10s}"
)

for source, key in [
    ("ERA5", "era_model_swe"),
    ("PRISM", "prism_model_swe"),
    ("Station", "station_model_swe"),
]:

    estimates = {
        d: results[d][key] * ratio
        for d in matched
    }

    total = sum(estimates.values())

    bias = (
        100 * (total - actual) / actual
        if actual > 0 else float("nan")
    )

    mae = mean(
        abs(estimates[d] - observed["SNOW"][d])
        for d in matched
    )

    print(
        f"{source:15s}"
        f" {inches(total):10.2f}"
        f" {bias:+9.1f}"
        f" {inches(mae):10.3f}"
    )


# PRISM temperature sensitivity test

path = PRISM / (
    f"PRISM_tmean_Unlikely_to_change_800m_"
    f"{YEAR}0101_{YEAR}1231_"
    f"{station['latitude']:.4f}_{station['longitude']:.4f}.csv"
)

if path.exists():
    lines = path.read_text(encoding="utf-8-sig").splitlines()

    start = next(
        i for i, line in enumerate(lines)
        if line.startswith("Date,")
    )

    prism_temp = {}

    for row in csv.DictReader(lines[start:]):

        day = date.fromisoformat(row["Date"])
        value = float(row["tmean (degrees C)"])

        if day in prism_temp:
            raise ValueError(f"Duplicate temperature: {day}")

        if not -100 < value < 100:
            raise ValueError(f"Invalid temperature: {day}")

        prism_temp[day] = value

    if set(prism_temp) != set(DATES):
        raise ValueError("Incomplete PRISM temperature data")

    historical = json.loads(
        (NOAA / "us_test_historical_slr_1991-2019.json")
        .read_text(encoding="utf-8")
    )["results"]

    slr = historical[STATION]["weighted_slr"]

    for day in matched:

        r = results[day]

        end_time = datetime(
            day.year, day.month, day.day, 12
        )
        start_time = end_time - timedelta(hours=24)

        a = index[start_time]
        b = index[end_time]

        pressure = mean(h["surface_pressure"][a:b])

        estimate = estimate_snowfall(
            r["prism_rr"],
            prism_temp[day],
            r["rh"] / 100,
            r["wind"],
            pressure,
            rh_reference="water",
        )

        r["prism_temp_snow"] = estimate["snow_mm"]
        r["prism_temp_swe"] = estimate["swe_mm"]

        r["era_temp_hist"] = r["prism_model_swe"] * slr
        r["prism_temp_hist"] = estimate["swe_mm"] * slr

    actual = sum(observed["SNOW"][d] for d in matched)

    print("\nTemperature and SLR sensitivity")
    print(f"Historical SLR: {slr:.2f}:1")
    print(f"Observed snowfall: {actual / 25.4:.2f} in")
    print(f"Matched days: {len(matched)}")
    print("All methods use PRISM precipitation.")

    print(
        f"\n{'Method':26s} {'Snow in':>9s}"
        f" {'Bias %':>9s} {'MAE in':>9s}"
    )

    for label, key in [
        ("ERA5 TG + variable SLR", "prism_model"),
        ("PRISM TG + variable SLR", "prism_temp_snow"),
        ("ERA5 TG + historical SLR", "era_temp_hist"),
        ("PRISM TG + historical SLR", "prism_temp_hist"),
    ]:

        snow = sum(results[d][key] for d in matched)

        bias = 100 * (snow - actual) / actual

        mae = mean(
            abs(results[d][key] - observed["SNOW"][d])
            for d in matched
        )

        print(
            f"{label:26s} {snow / 25.4:9.2f}"
            f" {bias:9.1f} {mae / 25.4:9.3f}"
        )

    print("\nMonthly temperature and snow-phase comparison")

    print(
        f"{'Month':>5s} {'Obs C':>7s}"
        f" {'ERA C':>7s} {'PRISM C':>8s}"
        f" {'ERA SWE':>8s} {'PR SWE':>8s}"
        f" {'Obs snow':>9s} {'ERA hist':>9s}"
        f" {'PR hist':>9s}"
    )

    for month in range(1, 13):

        days = [d for d in matched if d.month == month]

        if not days:
            continue

        obs_temp = mean(
            (observed["TMIN"][d] + observed["TMAX"][d]) / 2
            for d in days
            if d in observed["TMIN"] and d in observed["TMAX"]
        )

        era_temp = mean(results[d]["temp_c"] for d in days)
        pr_temp = mean(prism_temp[d] for d in days)

        era_swe = sum(
            results[d]["prism_model_swe"] for d in days
        ) / 25.4

        pr_swe = sum(
            results[d]["prism_temp_swe"] for d in days
        ) / 25.4

        obs_snow = sum(
            observed["SNOW"][d] for d in days
        ) / 25.4

        print(
            f"{month:5d} {obs_temp:7.2f}"
            f" {era_temp:7.2f} {pr_temp:8.2f}"
            f" {era_swe:8.2f} {pr_swe:8.2f}"
            f" {obs_snow:9.2f} {era_swe * slr:9.2f}"
            f" {pr_swe * slr:9.2f}"
        )

        print("\nHistorical monthly SLR validation")

    MIN_EVENTS = 10
    MIN_YEARS = 5

    monthly_slr = historical[STATION]["monthly"]

    monthly_estimates = {}

    print(
        f"{'Month':>5s} {'Events':>7s} {'Years':>6s}"
        f" {'SLR':>7s} {'Source':>8s}"
        f" {'Obs snow':>10s} {'Est snow':>10s}"
    )

    for month in range(1, 13):

        days = [d for d in matched if d.month == month]

        if not days:
            continue

        info = monthly_slr.get(str(month), {})

        events = info.get("events", 0)
        years = info.get("years", 0)

        if events >= MIN_EVENTS and years >= MIN_YEARS:
            ratio = info["weighted_slr"]
            source = "Monthly"
        else:
            ratio = slr
            source = "Annual"

        for day in days:
            monthly_estimates[day] = (
                results[day]["prism_temp_swe"] * ratio
            )

        obs_snow = sum(
            observed["SNOW"][d] for d in days
        ) / 25.4

        est_snow = sum(
            monthly_estimates[d] for d in days
        ) / 25.4

        print(
            f"{month:5d} {events:7d} {years:6d}"
            f" {ratio:7.2f} {source:>8s}"
            f" {obs_snow:10.2f} {est_snow:10.2f}"
        )

    snow = sum(monthly_estimates.values())

    bias = 100 * (snow - actual) / actual

    mae = mean(
        abs(monthly_estimates[d] - observed["SNOW"][d])
        for d in matched
    )

    print(f"\nObserved snowfall: {actual / 25.4:.2f} in")
    print(f"Monthly SLR estimate: {snow / 25.4:.2f} in")
    print(f"Bias: {bias:+.1f}%")
    print(f"Daily MAE: {mae / 25.4:.3f} in")