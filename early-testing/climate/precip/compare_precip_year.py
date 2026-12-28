import json
from datetime import date, timedelta
from statistics import mean

import test_fmi_annual as fmi
import test_thredds as ngcd

YEAR = 1995
dates = fmi.days_in_year(YEAR)

NAMES = {
    101932: "Sodankyla",
    100971: "Helsinki",
    101933: "Apukka",
}


def get_ngcd(station, day, variant):
    end = date.fromisoformat(day) + timedelta(days=1)

    path = ngcd.CACHE / f"type{variant}_{end:%Y%m%d}.json"
    record = json.loads(path.read_text(encoding="utf-8"))

    expected = [
        f"{day} 06:00:00",
        f"{end} 06:00:00",
    ]

    if record["bounds"] != expected:
        raise ValueError(f"Incorrect time bounds: {path}")

    return record["values"][NAMES[station]]["mm"]


for name, station in fmi.STATIONS.items():
    print(f"\n{name}")

    obs_path = fmi.CACHE / f"obs_{station}_{YEAR}.xml"

    if not obs_path.exists():
        raise FileNotFoundError(obs_path)

    observed, (lat, lon) = fmi.get_observations(station, YEAR)

    grid_path = fmi.CACHE / (
        f"grid_{station}_{YEAR}_RRday_{lat}_{lon}.json"
    )

    if not grid_path.exists():
        raise FileNotFoundError(grid_path)

    grid = fmi.get_grid(
        station, YEAR, "RRday", lat, lon
    )

    rows = []

    for day in dates:
        values = (
            observed["rrday"].get(day),
            grid.get(day),
            get_ngcd(station, day, 1),
            get_ngcd(station, day, 2),
        )

        if any(v is None for v in values):
            print(f"Missing data: {day}")
            continue

        rows.append((day, *values))

    print(f"\nMatched days: {len(rows)}/{len(dates)}")

    if not rows:
        continue

    print(f"{'Source':15} {'Total mm':>10} "
          f"{'MAE mm':>10} {'Bias %':>10}")

    observed_total = sum(r[1] for r in rows)

    for i, source in enumerate(
        ["Observed", "FMI grid", "NGCD Type 1", "NGCD Type 2"], 1
    ):
        total = sum(r[i] for r in rows)
        mae = mean(abs(r[i] - r[1]) for r in rows)
        bias = (total / observed_total - 1) * 100

        print(f"{source:15} {total:10.2f} "
              f"{mae:10.3f} {bias:10.2f}")


    print("\nFive largest NGCD Type 2 errors:")
    print(f"{'Date':12} {'Observed':>9} {'FMI':>9} "
          f"{'Type 1':>9} {'Type 2':>9} {'Error':>9}")

    for day, obs, fm, t1, t2 in sorted(
        rows, key=lambda r: abs(r[4] - r[1]), reverse=True
    )[:5]:
        print(f"{day:12} {obs:9.2f} {fm:9.2f} "
              f"{t1:9.2f} {t2:9.2f} {t2-obs:+9.2f}")

        targets = {
        101932: ["1995-10-28"],
        100971: ["1995-07-19"],
    }

    for target in targets.get(station, []):
        print(f"\nFive-day window around {target}:")
        center = date.fromisoformat(target)

        print(f"{'Date':12} {'Observed':>9} {'FMI':>9} "
              f"{'Type 1':>9} {'Type 2':>9}")

        for day, obs, fm, t1, t2 in rows:
            if abs((date.fromisoformat(day) - center).days) <= 2:
                print(f"{day:12} {obs:9.2f} {fm:9.2f} "
                      f"{t1:9.2f} {t2:9.2f}")

    print("\nThree heaviest observed precipitation days:")
    print(f"{'Date':12} {'Observed':>9} {'FMI':>9} "
          f"{'Type 1':>9} {'Type 2':>9}")

    for day, obs, fm, t1, t2 in sorted(
        rows, key=lambda r: r[1], reverse=True
    )[:3]:
        print(f"{day:12} {obs:9.2f} {fm:9.2f} "
              f"{t1:9.2f} {t2:9.2f}")

    