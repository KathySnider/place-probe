import json
from datetime import date, timedelta
from statistics import mean

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from climate.precip import test_fmi_annual as fmi
import test_thredds_temp_finland_type1 as ngcd

YEAR = 1995
DAYS = 365

NAMES = {
    101932: "Sodankyla",
    100971: "Helsinki",
    101933: "Apukka",
}


def report(label, pairs):
    if not pairs:
        print(f"{label}: No matched data")
        return

    ref = [r for r, v in pairs]
    val = [v for r, v in pairs]

    bias = mean(v - r for r, v in pairs)
    mae = mean(abs(v - r) for r, v in pairs)

    print(f"{label:27} {len(pairs):5} "
          f"{mean(ref):9.2f} {mean(val):9.2f} "
          f"{bias:9.3f} {mae:9.3f}")


for name, station in fmi.STATIONS.items():
    print(f"\n{name}")

    obs_path = fmi.CACHE / f"obs_{station}_{YEAR}.xml"

    if not obs_path.exists():
        raise FileNotFoundError(obs_path)

    observed, (lat, lon) = fmi.get_observations(
        station, YEAR
    )

    grid_path = fmi.CACHE / (
        f"grid_{station}_{YEAR}_Tday_{lat}_{lon}.json"
    )

    if not grid_path.exists():
        raise FileNotFoundError(grid_path)

    obs = observed["tday"]
    grid = fmi.get_grid(station, YEAR, "Tday", lat, lon)

    fmi_pairs = []
    ngcd_pairs = []
    proxy_pairs = []
    wet_days = []

    for i in range(DAYS):
        day = date(YEAR, 1, 1) + timedelta(days=i)
        tomorrow = day + timedelta(days=1)

        path = ngcd.CACHE / f"type1_{tomorrow:%Y%m%d}.json"
        record = json.loads(path.read_text(encoding="utf-8"))

        o = obs.get(str(day))
        g = grid.get(str(day))
        t = record["values"][NAMES[station]]
        next_o = obs.get(str(tomorrow))

        if o is None:
            continue

        if g is not None:
            fmi_pairs.append((o, g))

        if t is not None:
            ngcd_pairs.append((o, t))

            pr = observed["rrday"].get(str(day))
            if pr is not None and pr > 0:
                wet_days.append((str(day), pr, o, t))

            if next_o is not None:
                proxy = 0.75 * o + 0.25 * next_o
                proxy_pairs.append((proxy, t))

    print("\nAll temperatures in Celsius")
    print(f"{'Comparison':27} {'Days':>5} "
          f"{'Ref mean':>9} {'Grid mean':>9} "
          f"{'Bias':>9} {'MAE':>9}")

    report("FMI grid vs observed", fmi_pairs)
    report("NGCD vs observed", ngcd_pairs)
    report("NGCD vs adjusted proxy", proxy_pairs)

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