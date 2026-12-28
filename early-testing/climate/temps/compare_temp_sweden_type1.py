import csv
import json
from datetime import date, datetime, timedelta
from pathlib import Path
from statistics import mean

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from common.paths import SMHI_DERIVED_CACHE

from test_thredds_temp_sweden_type1 import CACHE

YEAR = 1993
DAYS = 365

CSV_PATH = SMHI_DERIVED_CACHE / "smhi_daily_1984-1993_snd-pr-tas.csv"

STATIONS = {
    "180940": "Kiruna",
    "134110": "Ostersund",
    "98210": "Stockholm",
}

with CSV_PATH.open(encoding="utf-8-sig", newline="") as f:
    smhi = {
        (r["station"], r["date"], r["variable"]): r
        for r in csv.DictReader(f)
        if r["year"] == str(YEAR)
    }


def report(label, pairs):
    if not pairs:
        print(f"{label}: No matched data")
        return

    ref = mean(r for r, v in pairs)
    val = mean(v for r, v in pairs)
    bias = mean(v - r for r, v in pairs)
    mae = mean(abs(v - r) for r, v in pairs)

    print(f"{label:27} {len(pairs):5} "
          f"{ref:9.2f} {val:9.2f} "
          f"{bias:9.3f} {mae:9.3f}")


for station, name in STATIONS.items():
    print(f"\n{name}")

    grid_pairs = []
    ngcd_pairs = []
    wet_days = []

    for i in range(DAYS):
        day = date(YEAR, 1, 1) + timedelta(days=i)
        tomorrow = day + timedelta(days=1)

        r = smhi.get((station, str(day), "tas"))
        p = smhi.get((station, str(day), "pr"))

        if not r or not r["station_value"] or not r["grid_value"]:
            print(f"Missing SMHI temperature: {day}")
            continue

        start = datetime.fromisoformat(f"{day}T00:00:00")
        end = start + timedelta(days=1)

        if (
            r["unit"] != "degC"
            or datetime.fromisoformat(r["grid_start_utc"]) != start
            or datetime.fromisoformat(r["grid_end_utc"]) != end
            or datetime.fromisoformat(r["station_start_utc"])
                not in (start, start + timedelta(seconds=1))
            or datetime.fromisoformat(r["station_end_utc"]) != end
        ):
            raise ValueError(f"Unexpected SMHI metadata: {day}")

        path = CACHE / f"type1_{tomorrow:%Y%m%d}.json"
        record = json.loads(path.read_text(encoding="utf-8"))

        o = float(r["station_value"])
        g = float(r["grid_value"])
        t = record["values"][name]

        if t is None:
            print(f"Missing NGCD temperature: {day}")
            continue

        grid_pairs.append((o, g))
        ngcd_pairs.append((o, t))

        if p and p["station_value"]:
            pr = float(p["station_value"])

            if pr > 0:
                wet_days.append((str(day), pr, o, t))

    print("\nAll temperatures in Celsius")
    print(f"{'Comparison':27} {'Days':>5} "
          f"{'Ref mean':>9} {'Grid mean':>9} "
          f"{'Bias':>9} {'MAE':>9}")

    report("GridClim vs observed", grid_pairs)
    report("NGCD vs observed", ngcd_pairs)

    near_freezing = [
        r for r in wet_days
        if min(abs(r[2]), abs(r[3])) <= 2
    ]

    disagreements = [
        r for r in wet_days
        if (r[2] <= 0) != (r[3] <= 0)
    ]

    print(f"\nPrecipitation days: {len(wet_days)}")
    print(f"Near freezing: {len(near_freezing)}")
    print(f"Freezing disagreements: {len(disagreements)}")

    print("Precipitation on disagreement days: "
          f"{sum(r[1] for r in disagreements):.2f} mm "
          f"of {sum(r[1] for r in wet_days):.2f} mm")