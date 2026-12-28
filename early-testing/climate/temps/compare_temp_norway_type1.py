import json
import os
from collections import Counter, defaultdict
from datetime import date, timedelta
from statistics import mean

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from climate.precip import test_norway_prcp as no
import test_thredds_temp_norway_type1 as ngcd

YEAR = 2020
DAYS = 366

STATIONS = {
    "SN90450": "Tromso",
    "SN50540": "Bergen",
    "SN15430": "Boverdal",
    "SN16610": "Fokstugu",
    "SN25830": "Finsevatn",
}

auth = (os.environ["FROST_CLIENT_ID"], "")
start = date(YEAR, 1, 1)
end = start + timedelta(days=DAYS - 1)

ELEMENT = "mean(air_temperature P1D)"

def get_frost_temp(station, offset="PT6H"):
    payload = no.json_get(
        no.FROST + "/observations/v0.jsonld",
        {
            "sources": station + ":0",
            "elements": ELEMENT,
            "referencetime": f"{start}/{end + timedelta(days=1)}",
            "timeoffsets": offset,
            "timeresolutions": "P1D",
            "levels": "default",
        },
        auth,
    )

    rows = defaultdict(list)

    for row in payload["data"]:
        day = date.fromisoformat(row["referenceTime"][:10])

        if not start <= day <= end:
            continue

        for obs in row["observations"]:
            if (
                obs["elementId"] != ELEMENT
                or obs.get("timeOffset") != offset
                or obs.get("timeResolution") != "P1D"
            ):
                continue

            if obs["unit"] != "degC":
                raise ValueError(f"Unexpected unit: {obs['unit']}")

            value = no.number(obs.get("value"))

            if value is not None:
                rows[day].append((value, obs.get("qualityCode")))

    # Exclude ambiguous duplicate records.
    data = {
        day: values[0]
        for day, values in rows.items()
        if len(values) == 1
    }

    return (
        {d: v for d, (v, q) in data.items()},
        {d: q for d, (v, q) in data.items()},
    )


for station, name in STATIONS.items():
    print(f"\n{name}")

    observed, quality = get_frost_temp(station)

    midnight, mq = get_frost_temp(station, "PT0H")

    if midnight:
        print(f"Midnight mean: {mean(midnight.values()):.3f} C")
        print(f"Midnight valid days: {len(midnight)}/{DAYS}")
        print(f"Midnight quality codes: {dict(Counter(mq.values()))}")

    precip, _ = no.get_frost(station, start, end, auth)

    print(f"Temperature quality codes: {dict(Counter(quality.values()))}")

    pairs = []
    wet_days = []

    for day in no.dates_between(start, end):
        path = ngcd.CACHE / f"type1_{day:%Y%m%d}.json"
        record = json.loads(path.read_text(encoding="utf-8"))

        expected = [
            f"{day - timedelta(days=1)} 06:00:00",
            f"{day} 06:00:00",
        ]

        if record["bounds"] != expected:
            raise ValueError(f"Incorrect time bounds: {path}")

        o = observed.get(day)
        t = record["values"][name]

        if o is None or t is None:
            continue

        pairs.append((o, t))

        pr = precip.get(day)

        if pr is not None and pr > 0:
            wet_days.append((day, pr, o, t))

    print(f"Matched temperature days: {len(pairs)}/{DAYS}")

    if not pairs:
        continue

    print(f"Observed mean: {mean(o for o, t in pairs):.3f} C")
    print(f"NGCD mean:     {mean(t for o, t in pairs):.3f} C")
    print(f"Bias:          {mean(t-o for o, t in pairs):+.3f} C")
    print(f"MAE:           {mean(abs(t-o) for o, t in pairs):.3f} C")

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