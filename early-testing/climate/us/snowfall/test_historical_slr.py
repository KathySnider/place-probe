import calendar
import json
import sys
from collections import defaultdict
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from common.paths import CACHE_ROOT

CACHE = CACHE_ROOT / "noaa"

STATIONS = {
    "USW00014914": "Fargo",
    "USC00040931": "Boca",
    "USW00094850": "Marquette",
}

START_YEAR = 1991
END_YEAR = 2019


def load_station(station):

    records = defaultdict(dict)

    for line in (
        CACHE / f"{station}.dly"
    ).read_text(encoding="ascii").splitlines():

        year = int(line[11:15])
        month = int(line[15:17])
        element = line[17:21]

        if not START_YEAR <= year <= END_YEAR:
            continue

        if element not in ("PRCP", "SNOW", "TMAX"):
            continue

        for day in range(
            1, calendar.monthrange(year, month)[1] + 1
        ):

            offset = 21 + (day - 1) * 8

            value = int(line[offset:offset + 5])
            mflag = line[offset + 5]
            qflag = line[offset + 6]

            if (
                value == -9999
                or qflag.strip()
                or mflag in ("P", "A")
            ):
                continue

            if element in ("PRCP", "SNOW") and value < 0:
                continue

            records[year, month, day][element] = (
                value / 10
                if element in ("PRCP", "TMAX")
                else value
            )

    return records


results = {}

for station, name in STATIONS.items():

    records = load_station(station)

    events = []

    for key, row in records.items():

        if not {"PRCP", "SNOW", "TMAX"} <= row.keys():
            continue

        # Conservative initial screen for predominantly
        # solid precipitation with measurable snowfall.

        if (
            row["TMAX"] <= 0
            and row["PRCP"] >= 1.0
            and row["SNOW"] > 0
        ):

            events.append({
                "year": key[0],
                "month": key[1],
                "prcp": row["PRCP"],
                "snow": row["SNOW"],
                "ratio": row["SNOW"] / row["PRCP"],
            })

    print(f"\n{name}")
    print(f"Training period: {START_YEAR}-{END_YEAR}")
    print(f"Eligible snowfall days: {len(events)}")

    if not events:
        print("No eligible data")
        continue

    years = {e["year"] for e in events}

    total_prcp = sum(e["prcp"] for e in events)
    total_snow = sum(e["snow"] for e in events)

    weighted_ratio = total_snow / total_prcp
    median_ratio = median(e["ratio"] for e in events)

    print(f"Years represented: {len(years)}/29")
    print(f"Precipitation-weighted SLR: {weighted_ratio:.2f}:1")
    print(f"Median daily SLR: {median_ratio:.2f}:1")

    print("\nMonthly historical SLR:")

    print(
        f"{'Month':>5s} {'Events':>7s}"
        f" {'Weighted SLR':>13s} {'Median SLR':>11s}"
    )

    
    monthly = {}
    for month in range(1, 13):

        selected = [
            e for e in events
            if e["month"] == month
        ]

        if not selected:
            continue

        weighted = (
            sum(e["snow"] for e in selected)
            / sum(e["prcp"] for e in selected)
        )

        med = median(e["ratio"] for e in selected)
        monthly[str(month)] = {
            "events": len(selected),
            "years": len({e["year"] for e in selected}),
            "weighted_slr": weighted,
            "median_slr": med,
        }
        
        print(
            f"{month:5d} {len(selected):7d}"
            f" {weighted:13.2f} {med:11.2f}"
        )

    results[station] = {
        "name": name,
        "events": len(events),
        "years": len(years),
        "weighted_slr": weighted_ratio,
        "median_slr": median_ratio,
        "monthly": monthly,
    }
    

path = CACHE / "us_test_historical_slr_1991-2019.json"

path.write_text(
    json.dumps({
        "training_period": "1991-2019",
        "maximum_tmax_c": 0,
        "minimum_prcp_mm": 1,
        "results": results,
    }, indent=2),
    encoding="utf-8",
)

print(f"\nCache: {path}")