import os
import math
import calendar
import time

from collections import Counter
from datetime import datetime, timedelta
from getpass import getpass

import requests
from pyproj import Transformer

FROST = "https://frost.met.no"
NVE = "https://gts.nve.no/api/GridTimeSeries"

STATION = "SN90450"
YEARS = [1991, 2005, 2020]

THEMES = {
    "rr": "mm",
    "rrl": "mm",
    "rrsc": "mm",
    "fsw": "mm",
    "sdfsw": "cm",
    "sd": "cm",
    "swe": "mm",
}

CLIENT_ID = (
    os.environ.get("FROST_CLIENT_ID")
    or getpass("Frost client ID: ")
)

session = requests.Session()
started = time.perf_counter()


def get_json(url, **kwargs):
    response = session.get(url, timeout=90, **kwargs)

    if not response.ok:
        print(f"HTTP status: {response.status_code}")
        print(response.text[:1500])

    response.raise_for_status()
    return response.json()


def valid_number(value):
    return (
        isinstance(value, (int, float))
        and math.isfinite(value)
        and value >= 0
    )


def parse_datetime(value):
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return datetime.strptime(
            value, "%d.%m.%Y %H:%M:%S"
        )


def get_station():
    result = get_json(
        f"{FROST}/sources/v0.jsonld",
        params={"ids": STATION},
        auth=(CLIENT_ID, ""),
    )

    station = result["data"][0]
    lon, lat = station["geometry"]["coordinates"][:2]

    print(f"Station: {station['name']}")
    print(f"Coordinates: {lat}, {lon}")
    print(
        f"Station elevation: "
        f"{station.get('masl')} m"
    )

    transformer = Transformer.from_crs(
        "EPSG:4326",
        "EPSG:25833",
        always_xy=True,
    )

    x, y = transformer.transform(lon, lat)

    return round(x), round(y)


def get_frost_snow(year):
    result = get_json(
        f"{FROST}/observations/v0.jsonld",
        params={
            "sources": f"{STATION}:0",
            "referencetime": (
                f"{year}-01-01/{year + 1}-01-01"
            ),
            "elements": (
                "over_time("
                "thickness_of_snowfall_amount P1D)"
            ),
            "timeoffsets": "PT6H",
        },
        auth=(CLIENT_ID, ""),
    )

    observed = {}
    duplicates = set()

    for record in result["data"]:
        day = record["referenceTime"][:10]

        if not day.startswith(str(year)):
            continue

        for obs in record["observations"]:
            value = obs.get("value")
            quality = obs.get("qualityCode")

            if not valid_number(value):
                continue

            if obs.get("unit") != "cm":
                raise ValueError(
                    f"Unexpected Frost unit: {obs}"
                )

            if day in observed:
                duplicates.add(day)
                continue

            observed[day] = (value, quality)

    for day in duplicates:
        observed.pop(day, None)

    print(f"Duplicate dates excluded: {len(duplicates)}")

    return observed


def get_senorge(x, y, year, theme):
    url = (
        f"{NVE}/{x}/{y}/"
        f"{year}-01-01/{year}-12-31/"
        f"{theme}.json"
    )

    result = get_json(url)

    unit = result["Unit"]
    nodata = result["NoDataValue"]

    if unit != THEMES[theme]:
        raise ValueError(
            f"{theme}: unexpected unit {unit}"
        )

    if result["TimeResolution"] != 1440:
        raise ValueError(
            f"{theme}: unexpected time resolution"
        )

    start = parse_datetime(result["StartDate"])
    end = parse_datetime(result["EndDate"])
    values = result["Data"]

    expected = 366 if calendar.isleap(year) else 365

    if len(values) != (end.date() - start.date()).days + 1:
        raise ValueError(
            f"{theme}: inconsistent date range"
        )

    daily = {}

    for i, value in enumerate(values):
        day = (start + timedelta(days=i)).date()

        if day.year != year:
            continue

        if value == nodata or not valid_number(value):
            continue

        daily[day.isoformat()] = value

    print(
        f"  {theme:7} {len(daily):3}/{expected} days "
        f"  Unit: {unit}"
        f"  Elevation: {result.get('Altitude')} m"
        f"  Start: {start}"
    )

    return daily, start.hour


def longest_snow_cover(depth, year):
    current = 0
    longest = 0
    day = datetime(year, 1, 1)

    while day.year == year:
        value = depth.get(day.date().isoformat())

        if value is not None and value >= 1:
            current += 1
            longest = max(longest, current)
        else:
            current = 0

        day += timedelta(days=1)

    return longest


def run_year(x, y, year):
    print(f"\nTromso - {year}")

    expected = 366 if calendar.isleap(year) else 365

    observed = get_frost_snow(year)

    print(f"Observed days: {len(observed)}/{expected}")

    print(
        "Quality codes:",
        dict(Counter(q for _, q in observed.values())),
    )

    data = {}
    hours = {}

    print("\nModel availability:")

    for theme in THEMES:
        data[theme], hours[theme] = get_senorge(
            x, y, year, theme
        )

    print("\nAnnual modeled totals"
          " (partial if days missing):")

    for theme in ["rr", "rrl", "rrsc", "fsw"]:
        total = sum(data[theme].values())

        print(
            f"  {theme:7}: "
            f"{total / 25.4:8.2f} inches water"
        )

    snow = data["sdfsw"]
    fsw = data["fsw"]
    depth = data["sd"]

    print(
        f"  Snowfall: {sum(snow.values()) / 2.54:.2f} inches"
    )

    slr_days = snow.keys() & fsw.keys()
    snow_mm = sum(snow[d] * 10 for d in slr_days)
    water_mm = sum(fsw[d] for d in slr_days)

    if water_mm > 0:
        print(
            f"  Effective SLR: "
            f"{snow_mm / water_mm:.2f}:1"
        )

    balance_days = (
        data["rr"].keys()
        & data["rrl"].keys()
        & data["rrsc"].keys()
    )

    balance = sum(
        data["rr"][d]
        - data["rrl"][d]
        - data["rrsc"][d]
        for d in balance_days
    )

    print(
        f"  PRCP - rain - snow SWE: "
        f"{balance / 25.4:.2f} inches"
        f" ({len(balance_days)} matched days)"
    )

    print("\nSnow on ground:")

    print(
        f"  Days with >= 1 cm: "
        f"{sum(v >= 1 for v in depth.values())}"
        f"/{len(depth)} valid days"
    )

    if depth:
        print(
            f"  Maximum depth: "
            f"{max(depth.values()) / 2.54:.2f} inches"
        )

    if data["swe"]:
        print(
            f"  Maximum snowpack SWE: "
            f"{max(data['swe'].values()) / 25.4:.2f} inches"
        )

    print(
        f"  Longest continuous observed-model cover: "
        f"{longest_snow_cover(depth, year)} days"
        " (calendar-year limited)"
    )

    if hours["sdfsw"] != 6:
        print(
            "\nWARNING: Model timestamps do not end at "
            "06:00. Verify time alignment before "
            "interpreting matched comparisons."
        )

    matched = sorted(observed.keys() & snow.keys())

    print("\nMatched fresh snowfall:")

    for label, accepted in [
        ("All numeric observations", None),
        ("Quality 0 only", {0}),
    ]:
        days = [
            d for d in matched
            if accepted is None
            or observed[d][1] in accepted
        ]

        obs_total = sum(
            observed[d][0] for d in days
        ) / 2.54

        model_total = sum(
            snow[d] for d in days
        ) / 2.54

        print(f"\n  {label}:")
        print(f"    Matched days: {len(days)}")
        print(f"    Observed: {obs_total:.2f} inches")
        print(f"    Modeled:  {model_total:.2f} inches")

        if obs_total > 0:
            error = (
                (model_total - obs_total)
                / obs_total * 100
            )

            print(f"    Error: {error:+.1f}%")

    unmatched = snow.keys() - observed.keys()

    print(
        f"\nModeled snowfall on days without "
        f"observations: "
        f"{sum(snow[d] for d in unmatched) / 2.54:.2f} inches"
    )


x, y = get_station()

print(f"UTM 33N coordinates: {x}, {y}")

for year in YEARS:
    run_year(x, y, year)

print(
    f"\nElapsed: "
    f"{time.perf_counter() - started:.2f} sec"
)