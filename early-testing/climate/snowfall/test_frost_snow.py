import os
import calendar
import math
import requests
from collections import Counter

CLIENT_ID = os.environ["FROST_CLIENT_ID"]

URL = "https://frost.met.no/observations/v0.jsonld"

ELEMENT = "over_time(thickness_of_snowfall_amount P1D)"

STATION = "SN90450:0"

for year in [1991, 2005, 2020]:
    print(f"\nTromso - {year}", flush=True)

    expected = 366 if calendar.isleap(year) else 365

    response = requests.get(
        URL,
        params={
            "sources": STATION,
            "referencetime": (
                f"{year}-01-01/{year + 1}-01-01"
            ),
            "elements": ELEMENT,
            "timeresolutions": "P1D",
            "timeoffsets": "PT6H"
        },
        auth=(CLIENT_ID, ""),
        timeout=60
    )

    if not response.ok:
        print(response.status_code, response.text)
        continue

    records = response.json()["data"]

    quality = Counter()
    monthly = Counter()
    negative = Counter()
    dates = set()
    valid = {}
    duplicates = 0

    for record in records:
        date = record["referenceTime"][:10]

        if not date.startswith(str(year)):
            continue

        for obs in record["observations"]:
            if obs["elementId"] != ELEMENT:
                continue

            if date in dates:
                duplicates += 1

            dates.add(date)

            value = obs.get("value")
            flag = obs.get("qualityCode")

            quality[flag] += 1

            if not isinstance(value, (int, float)):
                continue

            if not math.isfinite(value):
                continue

            if value < 0:
                negative[value] += 1
                continue

            if obs.get("unit") != "cm":
                continue

            if date not in valid:
                valid[date] = (value, flag)
                monthly[int(date[5:7])] += 1

    good = {
        date: value
        for date, (value, flag) in valid.items()
        if flag == 0
    }

    print(f"Dates returned: {len(dates)}/{expected}")
    print(f"Numeric valid days: {len(valid)}/{expected}")
    print(f"Quality 0 days: {len(good)}/{expected}")
    print(f"Duplicate dates: {duplicates}")
    print(f"Quality codes: {dict(quality)}")
    print(f"Negative values: {dict(negative)}")

    print("\nMonthly availability:")

    for month in range(1, 13):
        days = calendar.monthrange(year, month)[1]

        print(
            f"  {month:02d}: "
            f"{monthly[month]:2d}/{days} days"
        )

    if valid:
        total = sum(v for v, flag in valid.values())

        print(
            f"\nReported snowfall total: "
            f"{total / 2.54:.2f} inches"
        )

        print(
            f"Quality 0 snowfall subtotal: "
            f"{sum(good.values()) / 2.54:.2f} inches"
        )