import os
import math
import calendar
import time

from collections import Counter
from datetime import datetime, timedelta

import requests
from pyproj import Transformer

FROST = "https://frost.met.no"
NVE = "https://gts.nve.no/api/GridTimeSeries"

CLIENT_ID = os.environ["FROST_CLIENT_ID"]

TESTS = [
    ("Tromso", "SN90450", 69.6537, 18.9368,
     [1991, 2005, 2020]),

    ("Bergen - Florida", "SN50540", 60.383, 5.3327,
     [2020]),
]

THEMES = [
    "rr",       # Total precipitation
    "rrl",      # Rain
    "rrsc",     # Precipitation falling as snow
    "fsw",      # Fresh snow water equivalent
    "qsw",      # Snowmelt
    "qtt",      # Water supply from rain and snowmelt
    "tm",       # Temperature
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
        print(response.text[:1500])

    response.raise_for_status()
    return response.json()


def numeric(value):
    return (
        isinstance(value, (int, float))
        and math.isfinite(value)
    )


def get_model(x, y, year, theme):
    url = (
        f"{NVE}/{x}/{y}/"
        f"{year}-01-01/{year}-12-31/{theme}.json"
    )

    result = get_json(url)

    expected = 366 if calendar.isleap(year) else 365

    if len(result["Data"]) != expected:
        raise ValueError(
            f"{theme}: unexpected number of days"
        )

    if result["TimeResolution"] != 1440:
        raise ValueError(
            f"{theme}: unexpected time resolution"
        )

    if theme != "tm" and result["Unit"] != "mm":
        raise ValueError(
            f"{theme}: unexpected unit"
        )

    start = datetime.strptime(
        result["StartDate"],
        "%d.%m.%Y %H:%M:%S",
    )

    if start.date() != datetime(year, 1, 1).date():
        raise ValueError(
            f"{theme}: unexpected start date"
        )

    data = {}
    nodata = result["NoDataValue"]

    for i, value in enumerate(result["Data"]):
        if not numeric(value) or value == nodata:
            continue

        if theme != "tm" and value < 0:
            continue

        day = (start + timedelta(days=i)).date()
        data[day.isoformat()] = value

    print(
        f"  {theme:6} {len(data):3}/{expected} days"
        f"  Unit: {result['Unit']}"
        f"  Start: {start}"
    )

    if theme != "tm" and start.hour != 6:
        print("    WARNING: Unexpected observation hour")

    return data


def get_frost_prcp(station, year):
    result = get_json(
        f"{FROST}/observations/v0.jsonld",
        auth=(CLIENT_ID, ""),
        params={
            "sources": f"{station}:0",
            "referencetime": (
                f"{year}-01-01/{year + 1}-01-01"
            ),
            "elements": "sum(precipitation_amount P1D)",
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

            if not numeric(value) or value < 0:
                continue

            if obs.get("unit") != "mm":
                raise ValueError("Unexpected Frost unit")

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


def print_totals(data, days):
    print(
        f"{'PRCP':>8} {'Rain':>8} {'Snow':>8}"
        f" {'Fresh':>8} {'Melt':>8} {'Water':>8}"
        f" {'Excess':>8}"
    )

    for label, selected in days:
        totals = {
            theme: sum(
                data[theme][d] for d in selected
            ) / 25.4
            for theme in THEMES
            if theme != "tm"
        }

        excess = (
            totals["rrl"]
            + totals["rrsc"]
            - totals["rr"]
        )

        print(
            f"{label:<12}"
            f"{totals['rr']:8.2f}"
            f"{totals['rrl']:8.2f}"
            f"{totals['rrsc']:8.2f}"
            f"{totals['fsw']:8.2f}"
            f"{totals['qsw']:8.2f}"
            f"{totals['qtt']:8.2f}"
            f"{excess:8.2f}"
        )


def compare(label, actual, estimated):
    if not actual:
        print(f"  {label}: no matched values")
        return

    differences = [
        a - b for a, b in zip(actual, estimated)
    ]

    bias = sum(differences) / len(differences)

    mae = sum(
        abs(d) for d in differences
    ) / len(differences)

    print(
        f"  {label:<28}"
        f" Bias: {bias:+7.2f} mm"
        f" MAE: {mae:6.2f} mm"
    )


for name, station, lat, lon, years in TESTS:
    x, y = transformer.transform(lon, lat)
    x, y = round(x), round(y)

    for year in years:
        print(f"\n{'=' * 65}")
        print(f"{name} - {year}")

        data = {
            theme: get_model(x, y, year, theme)
            for theme in THEMES
        }

        common = sorted(
            set.intersection(
                *(set(v) for v in data.values())
            )
        )

        print(f"\nCommon model days: {len(common)}")

        print("\nMonthly totals (inches of water):")

        months = [
            (
                calendar.month_abbr[m],
                [
                    d for d in common
                    if int(d[5:7]) == m
                ],
            )
            for m in range(1, 13)
        ]

        print_totals(
            data,
            months + [("Annual", common)],
        )

        wet = [
            d for d in common
            if data["rr"][d] > 0
            or data["rrl"][d] > 0
            or data["rrsc"][d] > 0
        ]

        cold = [
            d for d in wet
            if data["tm"][d] <= 0.5
        ]

        warm = [
            d for d in wet
            if data["tm"][d] > 0.5
        ]

        print("\nPrecipitation totals by temperature:")
        print_totals(data, [
            ("Cold", cold),
            ("Warm", warm),
        ])

        print(f"Cold/wet days: {len(cold)}")
        print(f"Warm/wet days: {len(warm)}")

        print(
            "Days with both rain and snow:",
            sum(
                data["rrl"][d] > 0
                and data["rrsc"][d] > 0
                for d in common
            ),
        )

        print("\nTesting possible variable relationships:")

        rain = [data["rrl"][d] for d in wet]

        compare(
            "Rain vs total precipitation",
            rain,
            [data["rr"][d] for d in wet],
        )

        compare(
            "Rain vs PRCP minus snow",
            rain,
            [
                data["rr"][d] - data["rrsc"][d]
                for d in wet
            ],
        )

        compare(
            "Rain vs water supply",
            rain,
            [data["qtt"][d] for d in wet],
        )

        compare(
            "Rain vs PRCP-snow+melt",
            rain,
            [
                data["rr"][d]
                - data["rrsc"][d]
                + data["qsw"][d]
                for d in wet
            ],
        )

        compare(
            "Snow PRCP vs fresh SWE",
            [data["rrsc"][d] for d in wet],
            [data["fsw"][d] for d in wet],
        )

        print("\nLargest daily balance discrepancies (mm):")

        def excess(day):
            return (
                data["rrl"][day]
                + data["rrsc"][day]
                - data["rr"][day]
            )

        largest = sorted(
            common,
            key=lambda d: abs(excess(d)),
            reverse=True,
        )[:10]

        print(
            f"{'Date':<13}{'Temp':>7}{'PRCP':>7}"
            f"{'Rain':>7}{'Snow':>7}{'Melt':>7}"
            f"{'Water':>7}{'Diff':>7}"
        )

        for d in largest:
            print(
                f"{d:<13}"
                f"{data['tm'][d]:7.1f}"
                f"{data['rr'][d]:7.1f}"
                f"{data['rrl'][d]:7.1f}"
                f"{data['rrsc'][d]:7.1f}"
                f"{data['qsw'][d]:7.1f}"
                f"{data['qtt'][d]:7.1f}"
                f"{excess(d):7.1f}"
            )

        print("\nFrost precipitation comparison:")

        try:
            observed = get_frost_prcp(station, year)
        except requests.exceptions.HTTPError as exc:
            if exc.response.status_code in (404, 412):
                observed = {}
            else:
                raise

        print(f"Observed days: {len(observed)}")

        print(
            "Quality codes:",
            dict(Counter(q for _, q in observed.values())),
        )

        for label, accepted in [
            ("All numeric", None),
            ("Quality 0 only", {0}),
        ]:
            matched = [
                d for d in common
                if d in observed
                and (
                    accepted is None
                    or observed[d][1] in accepted
                )
            ]

            if not matched:
                continue

            obs_total = sum(
                observed[d][0] for d in matched
            )

            rr_total = sum(
                data["rr"][d] for d in matched
            )

            combined = sum(
                data["rrl"][d] + data["rrsc"][d]
                for d in matched
            )

            print(f"\n  {label}: {len(matched)} days")

            print(
                f"    Frost PRCP: "
                f"{obs_total / 25.4:.2f} inches"
            )

            print(
                f"    seNorge rr: "
                f"{rr_total / 25.4:.2f} inches"
            )

            print(
                f"    seNorge rain + snow: "
                f"{combined / 25.4:.2f} inches"
            )

            if obs_total > 0:
                print(
                    f"    rr error: "
                    f"{(rr_total / obs_total - 1) * 100:+.1f}%"
                )

                print(
                    f"    rain + snow error: "
                    f"{(combined / obs_total - 1) * 100:+.1f}%"
                )

print(
    f"\nElapsed: "
    f"{time.perf_counter() - started:.2f} sec"
)