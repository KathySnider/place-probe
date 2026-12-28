import requests
from collections import Counter
import calendar
import math

url = "https://api.weather.gc.ca/collections/climate-daily/items"

tests = [
    ("Revelstoke Airport Rd", "1176751", 1985),
    ("Revelstoke Airport Rd", "1176751", 1990),
    ("Revelstoke Airport Rd", "1176751", 1995),
    ("Revelstoke additional station", "1176754", 2008),
    ("Revelstoke additional station", "1176754", 2010),
    ("Revelstoke Airport AUTO", "1176755", 2015),
]

for name, station_id, year in tests:
    print(f"\n{name} - {year}", flush=True)

    params = {
        "CLIMATE_IDENTIFIER": station_id,
        "LOCAL_YEAR": year,
        "limit": 400,
        "f": "json",
    }

    response = requests.get(
        url, params=params, timeout=120
    )

    if not response.ok:
        print(response.status_code, response.text)
        continue

    data = response.json()
    records = [
        feature["properties"]
        for feature in data["features"]
    ]

    expected = 366 if calendar.isleap(year) else 365

    print(f"Records returned: {len(records)}/{expected}")

    dates = {r.get("LOCAL_DATE") for r in records}

    print(f"Unique dates: {len(dates)}")

    print("\nMonthly availability:")

    for month in range(1, 13):
        monthly = [
            r for r in records
            if r.get("LOCAL_MONTH") == month
        ]

        snow_count = sum(
            r.get("TOTAL_SNOW") is not None
            for r in monthly
        )

        depth_count = sum(
            r.get("SNOW_ON_GROUND") is not None
            for r in monthly
        )

        print(
            f"  {month:02d}: "
            f"Snow={snow_count:2d}, "
            f"Depth={depth_count:2d}, "
            f"Records={len(monthly):2d}"
        )

    for field in ["TOTAL_SNOW", "SNOW_ON_GROUND"]:
        valid = [
            r[field] for r in records
            if isinstance(r.get(field), (int, float))
            and math.isfinite(r[field])
            and r[field] >= 0
        ]

        flags = Counter(
            r.get(field + "_FLAG")
            for r in records
        )

        print(f"\n  {field}:")
        print(f"  Valid days: {len(valid)}/{expected}")
        print(f"  Flags: {dict(flags)}")

        if valid:
            if field == "TOTAL_SNOW":
                print(
                    f"  Recorded snowfall: "
                    f"{sum(valid) / 2.54:.2f} inches"
                )
            else:
                print(
                    f"  Days with >= 1 cm: "
                    f"{sum(v >= 1 for v in valid)}"
                )
                print(
                    f"  Maximum snow depth: "
                    f"{max(valid) / 2.54:.2f} inches"
                )

