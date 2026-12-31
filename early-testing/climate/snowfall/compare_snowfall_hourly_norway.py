"""Tromso 2020: isolate daily averaging effects using cached Frost data.

Hourly precipitation is labeled by the end of each accumulation hour.
Atmospheric conditions are sampled at its beginning. All depths are mm.
The final three estimates use identical hourly precipitation totals.
No data acquisition or changes to the snowfall model are performed.
"""
import calendar
import json
import math
from collections import Counter
from datetime import datetime, time, timedelta, timezone
from statistics import mean

from compare_snowfall_norway import (
    YEAR, STATION, START, END, DAYS, CACHE, RR, TG, SNOW,
    get_daily, inches,
)
from common.paths import FROST_CACHE
from frost_daily_inputs import load_daily_inputs
from snow_model import estimate_snowfall

HOURLY_RR = "sum(precipitation_amount PT1H)"
HOURLY_TG = "air_temperature"
RH = "relative_humidity"
WIND = "wind_speed"
PRESSURE = "surface_air_pressure"
QUALITY = {0, 1}

# The temperature, RH and pressure measurements are at 2 m;
# wind is measured at 10 m. No height assumption for precipitation.
UNITS = {
    HOURLY_RR: ("mm", None),
    HOURLY_TG: ("degC", 2),
    RH: ("percent", 2),
    WIND: ("m/s", 10),
    PRESSURE: ("hPa", 2),
}


def valid_value(obs):
    element = obs["elementId"]
    unit, height = UNITS[element]

    if obs["unit"] != unit:
        raise ValueError(f"Unexpected unit: {obs}")

    if height is not None:
        level = obs.get("level", {})
        if level.get("value") != height or level.get("unit") != "m":
            raise ValueError(f"Unexpected measurement height: {obs}")

    if obs.get("qualityCode") not in QUALITY:
        return None

    value = obs.get("value")
    if (not isinstance(value, (int, float)) or isinstance(value, bool)
            or not math.isfinite(value)):
        return None

    if element == RH and not 0 <= value <= 100:
        return None
    if element in (WIND, HOURLY_RR) and value < 0:
        return None
    if element == PRESSURE and value <= 0:
        return None

    return float(value)


def load_hourly(folder, elements):
    """Read raw monthly files, assigning RR to its starting timestamp."""
    result = {e: {} for e in elements}
    quality = Counter()

    for month in range(1, 13):
        start = datetime(YEAR, month, 1, 6,
                         tzinfo=timezone.utc) - timedelta(days=1)
        end = start + timedelta(days=calendar.monthrange(YEAR, month)[1])
        path = FROST_CACHE / folder / f"{STATION}_{YEAR}-{month:02d}.json"
        payload = json.loads(path.read_text(encoding="utf-8"))

        for record in payload["data"]:
            if record["sourceId"] != STATION + ":0":
                raise ValueError(f"Unexpected station: {record['sourceId']}")
            timestamp = datetime.fromisoformat(record["referenceTime"])

            for obs in record["observations"]:
                e = obs["elementId"]
                if e not in result:
                    continue
                if (obs.get("timeOffset") != "PT0H"
                        or obs.get("timeResolution") != "PT1H"):
                    raise ValueError(f"Unexpected hourly metadata: {obs}")

                # Raw precip/temp cache includes both monthly boundaries.
                # Trim each variable to its correct 24-hour window.
                if e == HOURLY_RR:
                    if not start <= timestamp <= end:
                        raise ValueError(f"Unexpected RR timestamp: {timestamp}")
                    if timestamp == start:
                        continue
                    key = timestamp - timedelta(hours=1)
                else:
                    if not start <= timestamp <= end:
                        raise ValueError(f"Unexpected sample time: {timestamp}")
                    if timestamp == end:
                        continue
                    key = timestamp

                if key in result[e]:
                    raise ValueError(f"Duplicate hourly record: {e} {key}")
                quality[(e, obs.get("qualityCode"))] += 1
                result[e][key] = valid_value(obs)

    for e in elements:
        print(f"{e}: {sum(v is not None for v in result[e].values())}"
              f"/{DAYS * 24} accepted hours")
        flags = {q: n for (element, q), n in quality.items() if element == e}
        print(f"  Quality codes: {flags}")
    return result


def table(label, days, observed, models):
    print(f"\n{label}: {len(days)} matched days")
    if not days:
        return
    obs = sum(observed[d] for d in days)
    print(f"Observed fresh snow: {inches(obs):.2f} in")
    print(f"{'Method':24} {'SWE in':>9} {'Snow in':>9} "
          f"{'Bias %':>9} {'MAE in':>9} {'SLR':>8}")
    for name, data in models.items():
        total = sum(data[d]["snow_mm"] for d in days)
        swe = sum(data[d]["swe_mm"] for d in days)
        mae = mean(abs(data[d]["snow_mm"] - observed[d]) for d in days)
        bias = f"{100 * (total - obs) / obs:+.2f}" if obs else "N/A"
        ratio = f"{total / swe:.2f}" if swe else "N/A"
        print(f"{name:24} {inches(swe):9.2f} {inches(total):9.2f} "
              f"{bias:>9} {inches(mae):9.3f} {ratio:>8}")


def main():
    print(f"Tromso - {YEAR}: daily vs hourly snowfall")
    print("Atmospheric sample: beginning of precipitation hour")
    print("RH reference: water (working assumption)")
    print("Original density model (default wind coefficient 26)")

    # Refuse to make any network requests. The existing helper will load
    # these three original Frost payloads because their paths exist.
    for key in ("precipitation", "temperature", "fresh_snow"):
        path = CACHE / f"{STATION}_{YEAR}_{key}.json"
        if not path.exists():
            raise FileNotFoundError(path)

    daily_rr, _ = get_daily(RR, "mm", "precipitation")
    daily_tg, _ = get_daily(TG, "degC", "temperature", default_level=True)
    snow_cm, snow_flags = get_daily(SNOW, "cm", "fresh_snow")
    observed = {d: v * 10 for d, v in snow_cm.items()}

    inputs = load_daily_inputs(YEAR, STATION)
    hourly = load_hourly("hourly_precip_temp", [HOURLY_RR, HOURLY_TG])
    hourly.update(load_hourly("hourly_snow_inputs", [RH, PRESSURE, WIND]))

    models = {
        "Station daily": {},
        "Hourly-derived daily": {},
        "Hourly phase only": {},
        "Fully hourly": {},
    }

    rr_pairs = []
    tg_pairs = []
    excluded = Counter()

    for i in range(DAYS):
        day = START + timedelta(days=i)
        start = datetime.combine(day - timedelta(days=1), time(6),
                                 tzinfo=timezone.utc)
        times = [start + timedelta(hours=h) for h in range(24)]

        rr = [hourly[HOURLY_RR].get(t) for t in times]
        tg = [hourly[HOURLY_TG].get(t) for t in times]

        # Pair complete hourly series with the original daily observations.
        if all(v is not None for v in rr) and day in daily_rr:
            rr_pairs.append((day, daily_rr[day], sum(rr)))
        if all(v is not None for v in tg) and day in daily_tg:
            tg_pairs.append((day, daily_tg[day], mean(tg)))

        if (day not in daily_rr or day not in daily_tg or day not in inputs):
            excluded["Missing daily inputs"] += 1
            continue
        if any(v is None for v in rr) or any(v is None for v in tg):
            excluded["Incomplete hourly RR or TG"] += 1
            print(f"Excluded {day}: incomplete hourly RR or TG")
            continue

        daily = inputs[day]
        common = (daily["rh"], daily["wind"], daily["pressure"])
        daily_original = estimate_snowfall(
            daily_rr[day], daily_tg[day], *common, rh_reference="water")
        daily_derived = estimate_snowfall(
            sum(rr), mean(tg), *common, rh_reference="water")

        swe = 0.0
        hourly_snow = 0.0
        missing = []

        for timestamp, precip, temp in zip(times, rr, tg):
            # Missing atmospheric data in a known dry hour cannot affect snow.
            if precip == 0:
                continue

            rh = hourly[RH].get(timestamp)
            wind = hourly[WIND].get(timestamp)
            pressure = hourly[PRESSURE].get(timestamp)
            if None in (rh, wind, pressure):
                missing.append((timestamp, precip))
                continue

            result = estimate_snowfall(
                precip, temp, rh / 100, wind, pressure,
                rh_reference="water")
            swe += result["swe_mm"]
            hourly_snow += result["snow_mm"]

        if missing:
            excluded["Missing atmospheric data during precipitation"] += 1
            print(f"Excluded {day}: missing atmospheric inputs during "
                  f"{len(missing)} wet hours ({sum(p for _, p in missing):.2f} mm)")
            continue

        models["Station daily"][day] = daily_original
        models["Hourly-derived daily"][day] = daily_derived
        models["Hourly phase only"][day] = {
            "swe_mm": swe,
            "snow_mm": swe * daily_derived["slr"],
        }
        models["Fully hourly"][day] = {
            "swe_mm": swe,
            "snow_mm": hourly_snow,
        }

    print(f"\nDaily RR check: {len(rr_pairs)}/{DAYS} matched days")
    if rr_pairs:
        print(f"  Observed daily RR: {sum(a for _, a, _ in rr_pairs):.2f} mm")
        print(f"  Summed hourly RR:  {sum(b for _, _, b in rr_pairs):.2f} mm")
        print(f"  MAE: {mean(abs(a-b) for _, a, b in rr_pairs):.3f} mm")
        bad_rr = [(d, a, b) for d, a, b in rr_pairs if abs(a-b) > 0.100001]
        print(f"  Days differing by more than 0.1 mm: {len(bad_rr)}")
        for d, a, b in sorted(bad_rr, key=lambda r: abs(r[1]-r[2]),
                               reverse=True)[:5]:
            print(f"    {d}: daily={a:.2f}, hourly={b:.2f}")

    print(f"\nDaily TG check: {len(tg_pairs)}/{DAYS} matched days")
    if tg_pairs:
        print(f"  PT6H daily TG: {mean(a for _, a, _ in tg_pairs):.3f} C")
        print(f"  Hourly TG mean: {mean(b for _, _, b in tg_pairs):.3f} C")
        print(f"  Daily MAE: {mean(abs(a-b) for _, a, b in tg_pairs):.3f} C")

    common = sorted(models["Station daily"])
    print(f"\nCommon model-input days: {len(common)}/{DAYS}")
    print(f"Excluded days: {dict(excluded)}")

    matched = [d for d in common if d in observed]
    table("All accepted snowfall references", matched, observed, models)
    strict = [d for d in matched if snow_flags[d] in {0, 1}]
    table("Quality 0/1 snowfall references", strict, observed, models)

    print("\nMonthly snowfall (inches; identical matched dates):")
    print(f"{'Month':>5} {'Days':>5} {'Observed':>9} {'Station':>9} "
          f"{'Derived':>9} {'Phase':>9} {'Hourly':>9}")
    for month in range(1, 13):
        dates = [d for d in matched if d.month == month]
        if not dates:
            continue
        totals = [inches(sum(data[d]["snow_mm"] for d in dates))
                  for data in models.values()]
        print(f"{month:5d} {len(dates):5d} "
              f"{inches(sum(observed[d] for d in dates)):9.2f} "
              + " ".join(f"{v:9.2f}" for v in totals))

    print("\nFive previously problematic days (snow in inches):")
    for month, day in [(1, 24), (4, 1), (5, 11), (2, 15), (3, 20)]:
        d = START.replace(month=month, day=day)
        if d not in matched:
            print(f"{d}: not in matched set")
            continue
        print(f"{d}: obs={inches(observed[d]):.2f}"
              + "".join(f"; {name}={inches(data[d]['snow_mm']):.2f}"
                        for name, data in models.items()))

    print("\nApparent SLR by wind speed:")

    groups = {
        "0-2 m/s": [],
        "2-4 m/s": [],
        "4-6 m/s": [],
        "6+ m/s": [],
    }

    for day in matched:

        result = models["Fully hourly"][day]

        start = datetime.combine(
            day - timedelta(days=1),
            time(6),
            tzinfo=timezone.utc,
        )

        times = [
            start + timedelta(hours=h)
            for h in range(24)
        ]

        wet_hours = [
            (hourly[HOURLY_RR][t], t)
            for t in times
            if hourly[HOURLY_RR][t] > 0
        ]

        precip = sum(p for p, t in wet_hours)

        if precip < 1.0 or observed[day] < 10.0:
            continue

        # Restrict to days modeled as virtually all snow.
        if result["swe_mm"] / precip < 0.99:
            continue

        # Precipitation-weighted wind and temperature.
        wind = sum(
            p * hourly[WIND][t] for p, t in wet_hours
        ) / precip

        temp = sum(
            p * hourly[HOURLY_TG][t] for p, t in wet_hours
        ) / precip

        if wind < 2:
            group = "0-2 m/s"
        elif wind < 4:
            group = "2-4 m/s"
        elif wind < 6:
            group = "4-6 m/s"
        else:
            group = "6+ m/s"

        groups[group].append((
            precip,
            observed[day],
            result["snow_mm"],
            wind,
            temp,
        ))

    print(
        f"{'Wind range':12s} {'Days':>5s}"
        f" {'Mean wind':>10s} {'Mean temp':>10s}"
        f" {'Apparent SLR':>13s} {'Model SLR':>10s}"
    )

    for group, rows in groups.items():

        if not rows:
            continue

        precip = sum(r[0] for r in rows)

        apparent = sum(r[1] for r in rows) / precip
        modeled = sum(r[2] for r in rows) / precip

        print(
            f"{group:12s} {len(rows):5d}"
            f" {mean(r[3] for r in rows):10.2f}"
            f" {mean(r[4] for r in rows):10.2f}"
            f" {apparent:13.2f}"
            f" {modeled:10.2f}"
        )
        
if __name__ == "__main__":
    main()
