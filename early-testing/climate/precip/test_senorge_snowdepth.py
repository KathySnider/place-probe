import os
import math
import calendar
import time

from collections import Counter
from datetime import date, timedelta

import requests
from pyproj import Transformer

FROST = "https://frost.met.no"
NVE = "https://gts.nve.no/api/GridTimeSeries"

CLIENT_ID = os.environ["FROST_CLIENT_ID"]

# Name, station ID, latitude, longitude, elevation, years
TESTS = [
    ("Bergen - Florida", "SN50540",
     60.383, 5.3327, 12, [1991, 2005, 2020]),

    ("Lillehammer - Saetherengen", "SN12680",
     61.0917, 10.4762, 240, [1991]),

    ("Sjusjoen - Storaasen", "SN12960",
     61.1638, 10.7088, 930, [1991, 2005, 2020]),

    ("Biri", "SN11900",
     60.9518, 10.5954, 190, [1991, 2005, 2020]),

    ("Roros", "SN10400",
     62.5742, 11.3787, 628, [1991]),

    ("Roros Airport", "SN10380",
     62.5781, 11.3487, 625, [2005, 2020]),

    ("Kirkenes Airport", "SN99370",
     69.7287, 29.9057, 89, [1991, 2005]),
]

session = requests.Session()

transformer = Transformer.from_crs(
    "EPSG:4326",
    "EPSG:25833",
    always_xy=True,
)

started = time.perf_counter()


def get_json(url, **kwargs):
    response = session.get(url, timeout=90, **kwargs)

    if not response.ok:
        print(f"HTTP status: {response.status_code}")
        print(response.text[:1000])

    response.raise_for_status()
    return response.json()


def valid(value):
    return (
        isinstance(value, (int, float))
        and math.isfinite(value)
        and value >= 0
    )


def get_frost_depth(station, year):
    result = get_json(
        f"{FROST}/observations/v0.jsonld",
        auth=(CLIENT_ID, ""),
        params={
            "sources": f"{station}:0",
            "referencetime": (
                f"{year}-01-01/{year + 1}-01-01"
            ),
            "elements": "surface_snow_thickness",
            "timeoffsets": "PT6H",
            "timeresolutions": "P1D",
        },
    )

    data = {}
    duplicates = set()

    for record in result["data"]:
        day = record["referenceTime"][:10]

        if not day.startswith(str(year)):
            continue

        for obs in record["observations"]:
            value = obs.get("value")

            if not valid(value):
                continue

            if obs.get("unit") != "cm":
                raise ValueError("Unexpected snow depth unit")

            if day in data:
                duplicates.add(day)
                continue

            data[day] = (
                value,
                obs.get("qualityCode"),
            )

    for day in duplicates:
        data.pop(day, None)

    return data


def get_model(lat, lon, year, theme):
    x, y = transformer.transform(lon, lat)

    url = (
        f"{NVE}/{round(x)}/{round(y)}/"
        f"{year}-01-01/{year}-12-31/{theme}.json"
    )

    result = get_json(url)

    expected = 366 if calendar.isleap(year) else 365

    if result["Unit"] != "cm":
        raise ValueError("Unexpected model unit")

    if result["TimeResolution"] != 1440:
        raise ValueError("Unexpected time resolution")

    if len(result["Data"]) != expected:
        raise ValueError("Unexpected model day count")

    if result["StartDate"] != f"01.01.{year} 06:00:00":
        raise ValueError("Unexpected start timestamp")

    data = {}
    start = date(year, 1, 1)

    for i, value in enumerate(result["Data"]):
        if valid(value) and value != result["NoDataValue"]:
            day = start + timedelta(days=i)
            data[day.isoformat()] = value

    return data, result.get("Altitude")


def compare_depth(observed, modeled, days):
    if not days:
        print("  No matched observations")
        return

    obs = [observed[d][0] for d in days]
    mod = [modeled[d] for d in days]

    errors = [
        m - o for o, m in zip(obs, mod)
    ]

    bias = sum(errors) / len(errors)
    mae = sum(abs(e) for e in errors) / len(errors)

    print(f"  Matched days: {len(days)}")

    print(
        f"  Mean depth bias: "
        f"{bias / 2.54:+.2f} inches"
    )

    print(
        f"  Mean absolute error: "
        f"{mae / 2.54:.2f} inches"
    )

    print(
        f"  Maximum observed depth: "
        f"{max(obs) / 2.54:.2f} inches"
    )

    print(
        f"  Maximum modeled depth: "
        f"{max(mod) / 2.54:.2f} inches"
    )

    print(
        f"  Observed days >= 1 cm: "
        f"{sum(v >= 1 for v in obs)}"
    )

    print(
        f"  Modeled days >= 1 cm: "
        f"{sum(v >= 1 for v in mod)}"
    )

    print(
        f"  Snow cover agreement: "
        f"{100 * sum((o >= 1) == (m >= 1) for o, m in zip(obs, mod)) / len(days):.1f}%"
    )


for name, station, lat, lon, elevation, years in TESTS:
    print(f"\n{'=' * 65}")
    print(name)

    for year in years:
        print(f"\n{year}")

        expected = 366 if calendar.isleap(year) else 365

        try:
            observed = get_frost_depth(station, year)
        except requests.exceptions.HTTPError as exc:
            if exc.response.status_code in (404, 412):
                print("No matching Frost observations")
                observed = {}
            else:
                raise

        modeled, altitude = get_model(
            lat, lon, year, "sd"
        )

        snowfall, _ = get_model(
            lat, lon, year, "sdfsw"
        )

        print(f"Station elevation: {elevation} m")
        print(f"Grid elevation: {altitude} m")
        print(f"Observed days: {len(observed)}/{expected}")
        print(f"Modeled days: {len(modeled)}/{expected}")

        print(
            "Quality codes:",
            dict(Counter(q for _, q in observed.values())),
        )

        matched = sorted(
            observed.keys() & modeled.keys()
        )

        print("\nAll matched observations:")
        compare_depth(observed, modeled, matched)

        quality_zero = [
            d for d in matched if observed[d][1] == 0
        ]

        print("\nQuality 0 only:")
        compare_depth(observed, modeled, quality_zero)

        print(
            f"\nAnnual modeled snowfall: "
            f"{sum(snowfall.values()) / 2.54:.2f} inches"
            f" ({len(snowfall)}/{expected} days)"
        )

        print(
            f"Annual modeled snow cover days: "
            f"{sum(v >= 1 for v in modeled.values())}"
        )


print(f"\n{'=' * 65}")
print("Lillehammer town center - model only")

for year in [1991, 2005, 2020]:
    depth, altitude = get_model(
        61.1153, 10.4662, year, "sd"
    )

    snowfall, _ = get_model(
        61.1153, 10.4662, year, "sdfsw"
    )

    print(f"\n{year}")
    print(f"Grid elevation: {altitude} m")
    print(f"Valid depth days: {len(depth)}")
    print(f"Valid snowfall days: {len(snowfall)}")

    print(
        f"Annual modeled snowfall: "
        f"{sum(snowfall.values()) / 2.54:.2f} inches"
    )

    print(
        f"Days with snow on ground: "
        f"{sum(v >= 1 for v in depth.values())}"
    )

    if depth:
        print(
            f"Maximum snow depth: "
            f"{max(depth.values()) / 2.54:.2f} inches"
        )

print(
    f"\nElapsed: "
    f"{time.perf_counter() - started:.2f} sec"
)