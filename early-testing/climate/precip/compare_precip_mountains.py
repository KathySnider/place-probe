import json
import os
from collections import Counter
from datetime import date, timedelta
from statistics import mean

import test_norway_prcp as no
import test_thredds_mountains as ngcd

YEAR = 2020
DAYS = 366

STATIONS = {
    "SN15430": "Boverdal",
    "SN16610": "Fokstugu",
    "SN25830": "Finsevatn",
}

client_id = os.environ.get("FROST_CLIENT_ID")

if not client_id:
    raise SystemExit("Set FROST_CLIENT_ID before running.")

auth = (client_id, "")
start = date(YEAR, 1, 1)
end = start + timedelta(days=DAYS - 1)


def get_ngcd(name, day, variant):
    path = ngcd.CACHE / f"type{variant}_{day:%Y%m%d}.json"
    record = json.loads(path.read_text(encoding="utf-8"))

    expected = [
        f"{day - timedelta(days=1)} 06:00:00",
        f"{day} 06:00:00",
    ]

    if record["bounds"] != expected:
        raise ValueError(f"Incorrect time bounds: {path}")

    return record["values"][name]["mm"]


for station, name in STATIONS.items():
    print(f"\n{name}")

    lat, lon, x, y = no.station_info(station, auth)

    frost, quality = no.get_frost(station, start, end, auth)
    senorge = no.get_nve(x, y, start, end)

    print(f"Frost quality codes: {dict(Counter(quality.values()))}")

    rows = []

    for day in no.dates_between(start, end):
        values = (
            frost.get(day),
            senorge.get(day),
            get_ngcd(name, day, 1),
            get_ngcd(name, day, 2),
        )

        if any(v is None for v in values):
            print(f"Missing data: {day}")
            continue

        rows.append((str(day), *values))

    print(f"\nMatched days: {len(rows)}/{DAYS}")

    if not rows:
        continue

    observed_total = sum(r[1] for r in rows)

    print(f"{'Source':15} {'Total mm':>10} "
          f"{'MAE mm':>10} {'Bias %':>10}")

    for i, source in enumerate(
        ["Observed", "seNorge", "NGCD Type 1", "NGCD Type 2"], 1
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
    print(f"{'Date':12} {'Observed':>9} {'seNorge':>9} "
          f"{'Type 1':>9} {'Type 2':>9} {'Error':>9}")

    for day, obs, sn, t1, t2 in sorted(
        rows, key=lambda r: abs(r[4] - r[1]), reverse=True
    )[:5]:
        print(f"{day:12} {obs:9.2f} {sn:9.2f} "
              f"{t1:9.2f} {t2:9.2f} {t2-obs:+9.2f}")