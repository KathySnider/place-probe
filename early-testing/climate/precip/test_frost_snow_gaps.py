import os
import math
import requests
import calendar
from collections import Counter
from datetime import date, timedelta

CLIENT_ID = os.environ["FROST_CLIENT_ID"]

URL = "https://frost.met.no/observations/v0.jsonld"

STATION = "SN90450:0"

SNOW = "over_time(thickness_of_snowfall_amount P1D)"
PRCP = "sum(precipitation_amount P1D)"
DEPTH = "surface_snow_thickness"

for year in [1991, 2005, 2020]:

    print(f"\nTromso - {year}", flush=True)

    response = requests.get(
        URL,
        params={
            "sources": STATION,
            "referencetime": (
                f"{year}-01-01/{year + 1}-01-01"
            ),
            "elements": ",".join([SNOW, PRCP, DEPTH]),
            "timeresolutions": "P1D",
            "timeoffsets": "PT6H"
        },
        auth=(CLIENT_ID, ""),
        timeout=60
    )

    if not response.ok:
        print(response.status_code, response.text)
        continue

    daily = {}
    negatives = Counter()
    duplicates = Counter()

    for record in response.json()["data"]:
        day = record["referenceTime"][:10]

        if not day.startswith(str(year)):
            continue

        values = daily.setdefault(day, {})

        for obs in record["observations"]:
            element = obs["elementId"]
            value = obs.get("value")

            if not isinstance(value, (int, float)):
                continue

            if not math.isfinite(value):
                continue

            if value < 0:
                negatives[(element, value)] += 1

            if element in values:
                duplicates[element] += 1
                continue

            values[element] = value

    expected = 366 if calendar.isleap(year) else 365

    counts = Counter()

    print("\nDays without valid fresh snowfall:")
    print("Date          PRCP(mm)   DEPTH(cm)")

    for offset in range(expected):

        day = (
            date(year, 1, 1) + timedelta(days=offset)
        ).isoformat()

        values = daily.get(day, {})

        snow = values.get(SNOW)
        prcp = values.get(PRCP)
        depth = values.get(DEPTH)

        if snow is not None and snow >= 0:
            counts["Snow reported"] += 1
            continue

        counts["Snow missing"] += 1

        if prcp is None:
            counts["Missing precipitation"] += 1
        elif prcp < 0:
            counts["Negative precipitation code"] += 1
        elif prcp == 0:
            counts["Zero recorded precipitation"] += 1
        else:
            counts["Positive precipitation"] += 1

        # Only display potentially interesting days.
        if (
            prcp is None
            or prcp != 0
            or (depth is not None and depth > 0)
        ):
            print(f"{day}    {str(prcp):>8}    "
                  f"{str(depth):>9}")

    print("\nSummary:")

    for key, value in counts.items():
        print(f"  {key}: {value}")

    print("\nNegative values:", dict(negatives))
    print("Duplicates:", dict(duplicates))