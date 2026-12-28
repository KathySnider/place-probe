import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from common.paths import SMHI_DERIVED_CACHE

import csv
import json
from datetime import date, datetime, timedelta
from pathlib import Path
from statistics import mean

from test_thredds_sweden import CACHE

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
        (r["station"], r["date"]): r
        for r in csv.DictReader(f)
        if r["year"] == str(YEAR)
        and r["variable"] == "pr"
    }


def get_ngcd(name, day, variant):
    end = day + timedelta(days=1)
    path = CACHE / f"type{variant}_{end:%Y%m%d}.json"

    record = json.loads(path.read_text(encoding="utf-8"))

    expected = [
        f"{day} 06:00:00",
        f"{end} 06:00:00",
    ]

    if record["bounds"] != expected:
        raise ValueError(f"Incorrect time bounds: {path}")

    return record["values"][name]["mm"]


for station, name in STATIONS.items():
    print(f"\n{name}")
    rows = []

    for i in range(DAYS):
        day = date(YEAR, 1, 1) + timedelta(days=i)
        r = smhi.get((station, str(day)))

        if not r or not r["station_value"] or not r["grid_value"]:
            print(f"Missing SMHI data: {day}")
            continue

        start = datetime.fromisoformat(f"{day}T06:00:00")
        end = start + timedelta(days=1)

        if (
            r["unit"] != "mm"
            or datetime.fromisoformat(r["grid_start_utc"]) != start
            or datetime.fromisoformat(r["grid_end_utc"]) != end
            or datetime.fromisoformat(r["station_start_utc"])
                not in (start, start + timedelta(seconds=1))
            or datetime.fromisoformat(r["station_end_utc"]) != end
        ):
            raise ValueError(f"Unexpected SMHI metadata: {day}")

        values = (
            float(r["station_value"]),
            float(r["grid_value"]),
            get_ngcd(name, day, 1),
            get_ngcd(name, day, 2),
        )

        if any(v is None for v in values):
            print(f"Missing data: {day}")
            continue

        rows.append((str(day), *values))

    print(f"Matched days: {len(rows)}/{DAYS}")

    if not rows:
        continue

    observed_total = sum(r[1] for r in rows)

    print(f"{'Source':15} {'Total mm':>10} "
          f"{'MAE mm':>10} {'Bias %':>10}")

    for i, source in enumerate(
        ["Observed", "GridClim", "NGCD Type 1", "NGCD Type 2"], 1
    ):
        total = sum(r[i] for r in rows)
        mae = mean(abs(r[i] - r[1]) for r in rows)
        bias = (
            f"{(total / observed_total - 1) * 100:.2f}"
            if observed_total else "N/A"
        )

        print(f"{source:15} {total:10.2f} "
              f"{mae:10.3f} {bias:>10}")

    print("\nFive largest NGCD Type 2 errors:")
    print(f"{'Date':12} {'Observed':>9} {'GridClim':>9} "
          f"{'Type 1':>9} {'Type 2':>9} {'Error':>9}")

    for day, obs, sm, t1, t2 in sorted(
        rows, key=lambda r: abs(r[4] - r[1]), reverse=True
    )[:5]:
        print(f"{day:12} {obs:9.2f} {sm:9.2f} "
              f"{t1:9.2f} {t2:9.2f} {t2-obs:+9.2f}")