"""Tromso 2020: station-input and NGCD-input snowfall experiments.

All depths are mm internally. Dates label the ending day of 06-06 UTC.
Frost humidity is provisionally interpreted relative to liquid water.
Only compare snowfall on the same days with usable reference observations.
"""
import json
import math
import os
import sys
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path
from statistics import mean

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from common.paths import FROST_CACHE, NGCD_CACHE
from climate.precip import test_norway_prcp as no
from frost_daily_inputs import load_daily_inputs
from snow_model import estimate_snowfall
from common.paths import SENORGE_CACHE

YEAR = 2020
STATION = "SN90450"
NAME = "Tromso"
VERSION = "26.09"
START = date(YEAR, 1, 1)
END = date(YEAR + 1, 1, 1)
DAYS = (END - START).days
CACHE = FROST_CACHE / "daily_snow_comparison"

# Include code 2 (not quality-controlled) as a provisional reference.
# Existing PT6H Tromso temperature observations are all code 2.
ACCEPTED_QUALITY = {0, 1, 2}
STRICT_SNOW_QUALITY = {0, 1}
RR = "sum(precipitation_amount P1D)"
TG = "mean(air_temperature P1D)"
SNOW = "over_time(thickness_of_snowfall_amount P1D)"


def number(value):
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return None
    return float(value) if math.isfinite(value) else None


def get_daily(element, unit, key, *, default_level=False):
    """Cache original Frost payload; exclude ambiguous or invalid dates."""
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"{STATION}_{YEAR}_{key}.json"

    if path.exists():
        payload = json.loads(path.read_text(encoding="utf-8"))
        print(f"{key}: cached")
    else:
        params = {
            "sources": STATION + ":0",
            "elements": element,
            "referencetime": f"{START}/{END}",
            "timeoffsets": "PT6H",
            "timeresolutions": "P1D",
        }
        if default_level:
            params["levels"] = "default"
        payload = no.json_get(
            no.FROST + "/observations/v0.jsonld",
            params,
            (os.environ["FROST_CLIENT_ID"], ""),
        )
        # Validate that this is a data response before publishing the cache.
        if not isinstance(payload.get("data"), list):
            raise ValueError(f"No data list in {key} response")
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False),
                       encoding="utf-8")
        tmp.replace(path)
        print(f"{key}: fetched")

    rows = defaultdict(list)
    quality = Counter()
    negatives = Counter()

    for record in payload["data"]:
        if record["sourceId"] != STATION + ":0":
            raise ValueError(f"Unexpected station: {record['sourceId']}")
        day = date.fromisoformat(record["referenceTime"][:10])
        if not START <= day < END:
            continue

        for obs in record["observations"]:
            if (obs["elementId"] != element
                    or obs.get("timeOffset") != "PT6H"
                    or obs.get("timeResolution") != "P1D"):
                continue
            if obs["unit"] != unit:
                raise ValueError(f"Unexpected unit for {key}: {obs['unit']}")
            value = number(obs.get("value"))
            flag = obs.get("qualityCode")
            quality[flag] += 1
            # Keep even invalid entries for duplicate detection.
            if value is not None and key != "temperature" and value < 0:
                negatives[value] += 1
                value = None
            rows[day].append((value, flag))

    duplicates = sum(len(items) > 1 for items in rows.values())
    data = {}
    flags = {}
    for day, items in rows.items():
        if len(items) != 1:
            continue
        value, flag = items[0]
        if value is not None and flag in ACCEPTED_QUALITY:
            data[day] = value
            flags[day] = flag

    print(f"  Accepted dates: {len(data)}/{DAYS}")
    print(f"  Quality codes returned: {dict(quality)}")
    print(f"  Ambiguous dates excluded: {duplicates}")
    if negatives:
        print(f"  Negative values excluded: {dict(negatives)}")
    return data, flags


def grid_value(day, variable, variant, subdir):
    path = (NGCD_CACHE / VERSION / variable / subdir
            / f"type{variant}_{day:%Y%m%d}.json")
    if not path.exists():
        return None
    record = json.loads(path.read_text(encoding="utf-8"))
    expected = [
        f"{day - timedelta(days=1)} 06:00:00",
        f"{day} 06:00:00",
    ]
    if record["bounds"] != expected:
        raise ValueError(f"Incorrect time bounds: {path}")

    value = record["values"].get(NAME)
    if variable == "RR":
        if value is None:
            return None
        value = value["mm"]
    value = number(value)
    if variable == "RR" and value is not None and value < 0:
        return None
    return value


def inches(mm):
    return mm / 25.4


def report(label, dates, observed, station, grid):
    print(f"\n{label}: {len(dates)} matched days")
    if not dates:
        return

    obs_total = sum(observed[d] for d in dates)
    print(f"{'Source':22s} {'Snow (in)':>10s} {'Bias (in)':>10s}"
          f" {'Bias %':>10s} {'MAE (in)':>10s}")
    print(f"{'Observed':22s} {inches(obs_total):10.2f}")

    for name, results in (("Station inputs", station), ("NGCD RR2 + TG1", grid)):
        total = sum(results[d]["snow_mm"] for d in dates)
        bias = total - obs_total
        pct = f"{100 * bias / obs_total:+.1f}" if obs_total > 0 else "N/A"
        mae = mean(abs(results[d]["snow_mm"] - observed[d]) for d in dates)
        print(f"{name:22s} {inches(total):10.2f} {inches(bias):+10.2f}"
              f" {pct:>10s} {inches(mae):10.3f}")

        swe = sum(results[d]["swe_mm"] for d in dates)
        slr = f"{total / swe:.2f}:1" if swe > 0 else "N/A"
        print(f"  Estimated SWE: {inches(swe):.2f} in; effective SLR: {slr}")


def main():
    print(f"{NAME} - {YEAR}")
    print("Humidity convention: water (working assumption)")
    print(f"Daily Frost quality codes accepted: {sorted(ACCEPTED_QUALITY)}")

    pr, _ = get_daily(RR, "mm", "precipitation")
    temp, _ = get_daily(TG, "degC", "temperature", default_level=True)
    fresh_cm, snow_flags = get_daily(SNOW, "cm", "fresh_snow")
    observed = {day: value * 10 for day, value in fresh_cm.items()}
    hourly = load_daily_inputs(YEAR, STATION)

    print(f"\nAccepted station RR total: {sum(pr.values()):.2f} mm")
    if temp:
        print(f"Accepted station TG mean: {mean(temp.values()):.3f} C")
    print(f"Usable observed fresh-snow subtotal: "
          f"{inches(sum(observed.values())):.2f} in ({len(observed)} days)")
    print("A subtotal is not an annual total if days are missing.")

    station = {}
    grid = {}
    grid_pr = {}
    grid_temp = {}

    for i in range(DAYS):
        day = START + timedelta(days=i)
        r = grid_value(day, "RR", 2, "norway")
        t = grid_value(day, "TG", 1, "norway_type1")
        if r is not None:
            grid_pr[day] = r
        if t is not None:
            grid_temp[day] = t

        inputs = hourly.get(day)
        if inputs is None:
            print(f"Missing atmospheric inputs {day}: "
                  f"station RR={pr.get(day)}, NGCD RR={r}")
            continue

        common = (inputs["rh"], inputs["wind"], inputs["pressure"])
        if day in pr and day in temp:
            station[day] = estimate_snowfall(
                pr[day], temp[day], *common, rh_reference="water")
        if r is not None and t is not None:
            grid[day] = estimate_snowfall(r, t, *common, rh_reference="water")

    print(f"\nNGCD RR days: {len(grid_pr)}/{DAYS}; "
          f"total {sum(grid_pr.values()):.2f} mm")
    if grid_temp:
        print(f"NGCD TG days: {len(grid_temp)}/{DAYS}; "
              f"mean {mean(grid_temp.values()):.3f} C")

    inputs_common = sorted(station.keys() & grid.keys())
    print(f"\nCommon model-input days: {len(inputs_common)}/{DAYS}")
    for name, results in (("Station inputs", station), ("NGCD RR2 + TG1", grid)):
        snow = sum(results[d]["snow_mm"] for d in inputs_common)
        print(f"  {name}: {inches(snow):.2f} in modeled snowfall")
    print("These are modeled subtotals, not measured annual snowfall.")

    matched = sorted(set(inputs_common) & observed.keys())
    report("All accepted snowfall reference days",
           matched, observed, station, grid)
    strict = [d for d in matched if snow_flags[d] in STRICT_SNOW_QUALITY]
    report("Quality 0/1 snowfall reference subset",
           strict, observed, station, grid)

    print("\nMonthly comparison (same matched days in each column):")
    print(f"{'Month':>5} {'Days':>5} {'Observed in':>12} "
          f"{'Station in':>12} {'NGCD in':>12}")
    for month in range(1, 13):
        dates = [d for d in matched if d.month == month]
        if not dates:
            print(f"{month:5d} {0:5d} {'N/A':>12} {'N/A':>12} {'N/A':>12}")
            continue
        print(f"{month:5d} {len(dates):5d} "
              f"{inches(sum(observed[d] for d in dates)):12.2f} "
              f"{inches(sum(station[d]['snow_mm'] for d in dates)):12.2f} "
              f"{inches(sum(grid[d]['snow_mm'] for d in dates)):12.2f}")

    print("\nFive largest NGCD daily snowfall errors (inches):")
    for day in sorted(matched,
                      key=lambda d: abs(grid[d]["snow_mm"] - observed[d]),
                      reverse=True)[:5]:
        print(f"{day}: observed {inches(observed[day]):.2f}, "
              f"station {inches(station[day]['snow_mm']):.2f}, "
              f"NGCD {inches(grid[day]['snow_mm']):.2f}")

        print("\nDetailed snowfall diagnostics:")

    worst = sorted(
        matched,
        key=lambda d: abs(
            grid[d]["snow_mm"] - observed[d]
        ),
        reverse=True,
    )[:5]

    for day in worst:

        print(f"\n{day}")
        print(f"  Observed snow: {inches(observed[day]):.2f} in")
        print(f"  RH: {hourly[day]['rh'] * 100:.1f}%")
        print(f"  Wind: {hourly[day]['wind']:.2f} m/s")

        for name, p, t, result in [
            ("Station", pr[day], temp[day], station[day]),
            ("NGCD", grid_pr[day], grid_temp[day], grid[day]),
        ]:
            print(f"  {name}:")
            print(f"    Precipitation: {p:.2f} mm")
            print(f"    Temperature: {t:.2f} C")
            print(f"    Wet bulb: {result['wet_bulb_c']:.2f} C")
            print(f"    Snow fraction: {result['snow_fraction']:.3f}")
            print(f"    Estimated SWE: {result['swe_mm']:.2f} mm")
            print(f"    Estimated SLR: {result['slr']:.2f}:1")

            if result["swe_mm"] > 0:
                required = observed[day] / result["swe_mm"]
                print(f"    Required SLR: {required:.2f}:1")

            if p > 0:
                minimum = observed[day] / p
                print(f"    SLR if all precip were snow: {minimum:.2f}:1")    

    print(f"\nFrost daily cache: {CACHE}")

    print("\nWind coefficient sensitivity:")

    for name, results, temperatures in [
        ("Station", station, temp),
        ("NGCD", grid, grid_temp),
    ]:

        print(f"\n{name}")
        print(
            f"{'Wind coeff':>10} {'Snow (in)':>10}"
            f" {'Bias %':>10} {'MAE (in)':>10}"
        )

        actual = sum(observed[d] for d in matched)

        for coefficient in [26.0, 19.5, 13.0, 6.5, 0.0]:

            estimates = []

            for day in matched:

                density = (
                    109.0
                    + 6.0 * temperatures[day]
                    + coefficient * math.sqrt(hourly[day]["wind"])
                )

                density = max(50.0, min(450.0, density))

                ratio = 1000.0 / density

                snow = results[day]["swe_mm"] * ratio

                estimates.append(snow)

            total = sum(estimates)

            bias = 100 * (total - actual) / actual

            mae = mean(
                abs(s - observed[d])
                for d, s in zip(matched, estimates)
            )

            print(
                f"{coefficient:10.1f}"
                f" {inches(total):10.2f}"
                f" {bias:10.2f}"
                f" {inches(mae):10.3f}"
            )

    print("\nseNorge precipitation comparison:")

    # Previously verified Tromso UTM coordinates.
    x, y = 652672, 7732176

    SENORGE_CACHE.mkdir(parents=True, exist_ok=True)

    path = (
        SENORGE_CACHE / f"{STATION}_{YEAR}_nve_rr.json"
    )

    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))

        senorge = {
            date.fromisoformat(d): v
            for d, v in data.items()
        }

        print("seNorge: cached")

    else:
        senorge = no.get_nve(
            x, y, START, END - timedelta(days=1)
        )

        path.write_text(
            json.dumps({
                str(d): v for d, v in senorge.items()
            }),
            encoding="utf-8"
        )

    print(f"seNorge days: {len(senorge)}/{DAYS}")
    print(f"seNorge precipitation: {sum(senorge.values()):.2f} mm")

    path = SENORGE_CACHE / (
        f"{STATION}_{YEAR}_senorge2018_rr_23.11.json"
    )

    payload = json.loads(path.read_text(encoding="utf-8"))

    thredds = {
        date.fromisoformat(d): v
        for d, v in payload["values"].items()
        if v is not None
    }

    print(f"THREDDS days: {len(thredds)}/{DAYS}")
    print(f"THREDDS precipitation: {sum(thredds.values()):.2f} mm")

    sn_station = {}
    sn_ngcd = {}
    th_station = {}
    th_ngcd = {}

    dates = sorted(set(matched) & senorge.keys() & thredds.keys())

    for day in dates:

        daily = hourly[day]

        common = (
            daily["rh"],
            daily["wind"],
            daily["pressure"],
        )

        sn_station[day] = estimate_snowfall(
            senorge[day], temp[day], *common,
            rh_reference="water"
        )

        sn_ngcd[day] = estimate_snowfall(
            senorge[day], grid_temp[day], *common,
            rh_reference="water"
        )

        th_station[day] = estimate_snowfall(
            thredds[day], temp[day], *common,
            rh_reference="water"
        )

        th_ngcd[day] = estimate_snowfall(
            thredds[day], grid_temp[day], *common,
            rh_reference="water"
        )

    actual = sum(observed[d] for d in dates)

    print(f"\nMatched days: {len(dates)}")
    print(f"Observed snowfall: {inches(actual):.2f} in")

    print(
        f"{'Source':25s} {'SWE in':>10s}"
        f" {'Snow in':>10s} {'Bias %':>10s}"
        f" {'MAE in':>10s}"
    )

    for name, results in [
        ("Frost RR + Frost TG", station),
        ("NGCD RR2 + NGCD TG1", grid),
        ("NVE RR + Frost TG", sn_station),
        ("NVE RR + NGCD TG1", sn_ngcd),
        ("THREDDS RR + Frost TG", th_station),
        ("THREDDS RR + NGCD TG1", th_ngcd),
    ]:

        snow = sum(results[d]["snow_mm"] for d in dates)
        swe = sum(results[d]["swe_mm"] for d in dates)

        bias = 100 * (snow - actual) / actual

        mae = mean(
            abs(results[d]["snow_mm"] - observed[d])
            for d in dates
        )

        print(
            f"{name:25s} {inches(swe):10.2f}"
            f" {inches(snow):10.2f}"
            f" {bias:10.2f}"
            f" {inches(mae):10.3f}"
        )
            
if __name__ == "__main__":
    main()
