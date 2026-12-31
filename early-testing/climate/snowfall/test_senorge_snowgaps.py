import os
import math
import time

from collections import Counter
from datetime import date, timedelta

import requests

FROST = "https://frost.met.no"
NVE = "https://gts.nve.no/api/GridTimeSeries"

CLIENT_ID = os.environ["FROST_CLIENT_ID"]

STATION = "SN90450:0"
X, Y = 652672, 7732176

YEARS = [1991, 2005, 2020]

ELEMENTS = {
    "over_time(thickness_of_snowfall_amount P1D)": "snow",
    "surface_snow_thickness": "depth",
    "sum(precipitation_amount P1D)": "prcp",
    "mean(air_temperature P1D)": "temp",
}

BUCKETS = [
    "0",
    ">0 to <1",
    "1 to <5",
    "5 to <10",
    "10 to <25",
    "25+",
]

session = requests.Session()
started = time.perf_counter()


def get_json(url, **kwargs):
    response = session.get(url, timeout=90, **kwargs)

    if not response.ok:
        print(f"HTTP status: {response.status_code}")
        print(response.text[:2000])

    response.raise_for_status()
    return response.json()


def numeric(value):
    return (
        isinstance(value, (int, float))
        and math.isfinite(value)
    )


def get_observations(year):
    result = get_json(
        f"{FROST}/observations/v0.jsonld",
        auth=(CLIENT_ID, ""),
        params={
            "sources": STATION,
            "referencetime": (
                f"{year - 1}-12-31/{year + 1}-01-01"
            ),
            "elements": ",".join(ELEMENTS),
            "timeoffsets": "PT6H",
        },
    )

    data = {}
    duplicates = set()
    negative = Counter()
    units = {}

    for record in result["data"]:
        day = date.fromisoformat(
            record["referenceTime"][:10]
        )

        for obs in record["observations"]:
            element = ELEMENTS.get(obs["elementId"])
            value = obs.get("value")

            if element is None or not numeric(value):
                continue

            if obs.get("timeResolution") != "P1D":
                continue

            units[element] = obs.get("unit")

            if element != "temp" and value < 0:
                negative[element] += 1
                continue

            key = (day, element)

            if key in data:
                duplicates.add(key)
                continue

            data[key] = value

    for key in duplicates:
        data.pop(key, None)

    print("Observation units:", units)
    print("Negative codes excluded:", dict(negative))
    print("Duplicate values excluded:", len(duplicates))

    expected_units = {
        "snow": "cm",
        "depth": "cm",
        "prcp": "mm",
        "temp": "degC",
    }

    for element, unit in units.items():
        if unit != expected_units[element]:
            raise ValueError(
                f"Unexpected unit: {element} = {unit}"
            )

    return data


def get_model_snow(year):
    url = (
        f"{NVE}/{X}/{Y}/"
        f"{year}-01-01/{year}-12-31/sdfsw.json"
    )

    result = get_json(url)

    if result["Unit"] != "cm":
        raise ValueError("Unexpected snowfall unit")

    if result["TimeResolution"] != 1440:
        raise ValueError("Unexpected time resolution")

    start = date.fromisoformat(
        f"{year}-01-01"
    )

    end = date(year + 1, 1, 1)
    expected = (end - start).days

    print("Model start:", result["StartDate"])
    print("Model end:", result["EndDate"])

    if len(result["Data"]) != expected:
        raise ValueError("Unexpected number of model days")

    if result["StartDate"] != f"01.01.{year} 06:00:00":
        raise ValueError("Unexpected model start timestamp")

    data = {}
    nodata = result["NoDataValue"]

    for i, value in enumerate(result["Data"]):
        if numeric(value) and value >= 0 and value != nodata:
            day = start + timedelta(days=i)
            data[day] = value

    return data


def bucket(value):
    if value == 0:
        return "0"
    if value < 1:
        return ">0 to <1"
    if value < 5:
        return "1 to <5"
    if value < 10:
        return "5 to <10"
    if value < 25:
        return "10 to <25"
    return "25+"


def fmt(value):
    if value is None:
        return "--"
    return f"{value:.1f}"


def print_buckets(reported, missing):
    print(
        f"{'Snow (cm)':<14}"
        f"{'Reported':>10}"
        f"{'Missing':>10}"
        f"{'Missing %':>12}"
    )

    for name in BUCKETS:
        r = reported[name]
        m = missing[name]
        total = r + m

        pct = f"{100 * m / total:.1f}%" if total else "--"

        print(
            f"{name:<14}"
            f"{r:>10}"
            f"{m:>10}"
            f"{pct:>12}"
        )


combined_reported = Counter()
combined_missing = Counter()

for year in YEARS:
    print(f"\n{'=' * 65}")
    print(f"Tromso - {year}")

    obs = get_observations(year)
    model = get_model_snow(year)

    reported = Counter()
    missing = Counter()
    missing_months = Counter()
    missing_snow_total = 0

    missing_wet = 0
    missing_cold_wet = 0
    missing_depth_increase = 0

    events = []

    for day, modeled_snow in sorted(model.items()):
        observed_snow = obs.get((day, "snow"))
        category = bucket(modeled_snow)

        if observed_snow is not None:
            reported[category] += 1
            continue

        missing[category] += 1
        missing_months[day.month] += 1
        missing_snow_total += modeled_snow

        prcp = obs.get((day, "prcp"))
        temp = obs.get((day, "temp"))
        depth = obs.get((day, "depth"))

        yesterday = day - timedelta(days=1)
        previous_depth = obs.get((yesterday, "depth"))

        change = None

        if depth is not None and previous_depth is not None:
            change = depth - previous_depth

        wet = prcp is not None and prcp > 0
        cold_wet = wet and temp is not None and temp <= 0.5
        increased = change is not None and change > 0

        missing_wet += int(wet)
        missing_cold_wet += int(cold_wet)
        missing_depth_increase += int(increased)

        if modeled_snow > 0 or increased or cold_wet:
            events.append((
                day,
                modeled_snow,
                prcp,
                temp,
                depth,
                change,
            ))

    print("\nMissing observations by modeled snowfall:")
    print_buckets(reported, missing)

    print("\nMonthly missing days:")

    for month in range(1, 13):
        print(f"  {month:02}: {missing_months[month]}")

    print("\nPotential missed snowfall events:")

    print(
        f"{'Date':<13}"
        f"{'Model(cm)':>10}"
        f"{'PRCP(mm)':>10}"
        f"{'Temp(C)':>10}"
        f"{'Depth(cm)':>11}"
        f"{'Change(cm)':>12}"
    )

    for day, snow, prcp, temp, depth, change in events:
        print(
            f"{str(day):<13}"
            f"{fmt(snow):>10}"
            f"{fmt(prcp):>10}"
            f"{fmt(temp):>10}"
            f"{fmt(depth):>11}"
            f"{fmt(change):>12}"
        )

    print("\nSummary:")
    print(f"  Valid model days: {len(model)}")
    print(f"  Snow reported: {sum(reported.values())}")
    print(f"  Snow missing: {sum(missing.values())}")
    print(f"  Missing days with precipitation: {missing_wet}")
    print(f"  Missing cold/wet days: {missing_cold_wet}")
    print(
        f"  Missing days with depth increase: "
        f"{missing_depth_increase}"
    )
    print(
        f"  Modeled snowfall on missing days: "
        f"{missing_snow_total / 2.54:.2f} inches"
    )

    combined_reported.update(reported)
    combined_missing.update(missing)

print(f"\n{'=' * 65}")
print("Combined results - all three years\n")

print_buckets(combined_reported, combined_missing)

print(
    f"\nElapsed: "
    f"{time.perf_counter() - started:.2f} sec"
)