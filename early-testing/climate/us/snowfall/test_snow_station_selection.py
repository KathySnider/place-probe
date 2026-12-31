import json
import math
import sys
from pathlib import Path
from statistics import mean

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from common.paths import CACHE_ROOT

CACHE = CACHE_ROOT / "prism"

data = json.loads(
    (CACHE / "us_test_snow_station_climate_january.json")
    .read_text(encoding="utf-8")
)["results"]

MAX_DISTANCE = 50
MAX_ELEV_DIFF = 500
MAX_TEMP_DIFF = 2
MAX_PRECIP_RATIO = 1.25

# Deduplicate stations appearing near multiple towns.

stations = {}

for town in data.values():
    for station in town["stations"]:
        stations[station["station_id"]] = station

print(f"Unique stations: {len(stations)}")

print(
    "Standard snowfall normals:",
    sum(s["flag"] == "S" for s in stations.values()),
)


def distance_km(a, b):

    p1 = math.radians(a["latitude"])
    p2 = math.radians(b["latitude"])
    dp = p2 - p1

    dl = math.radians(
        b["longitude"] - a["longitude"]
    )

    h = (
        math.sin(dp / 2) ** 2
        + math.cos(p1) * math.cos(p2)
        * math.sin(dl / 2) ** 2
    )

    return 6371.0088 * 2 * math.asin(
        math.sqrt(min(1.0, h))
    )


def similar_elevation(a, b):

    return abs(
        a["elevation_ft"] - b["elevation_ft"]
    ) <= MAX_ELEV_DIFF


def similar_climate(a, b):

    if abs(a["tmean"] - b["tmean"]) > MAX_TEMP_DIFF:
        return False

    if min(a["ppt"], b["ppt"]) <= 0:
        return False

    ratio = max(a["ppt"], b["ppt"]) / min(
        a["ppt"], b["ppt"]
    )

    return ratio <= MAX_PRECIP_RATIO


METHODS = {
    "Distance": lambda a, b: True,
    "Elevation": similar_elevation,
    "Climate": lambda a, b: (
        similar_elevation(a, b)
        and similar_climate(a, b)
    ),
}

results = {name: {} for name in METHODS}

for sid, target in stations.items():

    nearby = []

    for other_id, candidate in stations.items():

        # Hide the target station's own snowfall normal.
        if sid == other_id:
            continue

        distance = distance_km(target, candidate)

        if distance <= MAX_DISTANCE:
            nearby.append((distance, other_id))

    nearby.sort()

    for method, eligible in METHODS.items():

        for distance, other_id in nearby:

            candidate = stations[other_id]

            if not eligible(target, candidate):
                continue

            predicted = candidate["snowfall_in"]
            observed = target["snowfall_in"]

            results[method][sid] = {
                "selected": other_id,
                "distance_km": distance,
                "observed": observed,
                "predicted": predicted,
                "error": predicted - observed,
            }

            break


def report(ids, methods):

    ids = sorted(ids)

    if not ids:
        print("No matched targets")
        return

    print(
        f"{'Method':14s} {'Targets':>8s}"
        f" {'Bias in':>10s} {'MAE in':>10s}"
        f" {'RMSE in':>10s}"
    )

    for method in methods:

        errors = [
            results[method][sid]["error"]
            for sid in ids
        ]

        print(
            f"{method:14s} {len(errors):8d}"
            f" {mean(errors):+10.2f}"
            f" {mean(abs(e) for e in errors):10.2f}"
            f" {math.sqrt(mean(e**2 for e in errors)):10.2f}"
        )


print("\nPrediction coverage:")

for method in METHODS:

    print(
        f"  {method:14s}: "
        f"{len(results[method])}/{len(stations)}"
    )


# Each method must be compared on identical targets.

for method in ("Elevation", "Climate"):

    common = (
        results["Distance"].keys()
        & results[method].keys()
    )

    print(f"\nDistance versus {method}:")
    report(common, ("Distance", method))


common = set.intersection(
    *(set(r) for r in results.values())
)

print("\nAll three methods on identical targets:")
report(common, METHODS)

standard = {
    sid for sid in common
    if stations[sid]["flag"] == "S"
}

print("\nStandard-quality reference subset:")
report(standard, METHODS)


print("\nIndividual predictions (inches):")

print(
    f"{'Target station':14s} {'Observed':>9s}"
    f" {'Distance':>9s} {'Elevation':>10s}"
    f" {'Climate':>9s}"
)

for sid in sorted(stations):

    observed = stations[sid]["snowfall_in"]

    values = []

    for method in METHODS:

        record = results[method].get(sid)

        values.append(
            f"{record['predicted']:.1f}"
            if record else "--"
        )

    print(
        f"{sid:14s} {observed:9.1f}"
        f" {values[0]:>9s}"
        f" {values[1]:>10s}"
        f" {values[2]:>9s}"
    )


print("\nEffect of climate screening on matched targets:")

better = worse = unchanged = 0

for sid in common:

    before = abs(results["Distance"][sid]["error"])
    after = abs(results["Climate"][sid]["error"])

    if after < before:
        better += 1
    elif after > before:
        worse += 1
    else:
        unchanged += 1

print(f"  Improved:  {better}")
print(f"  Worsened:  {worse}")
print(f"  Unchanged: {unchanged}")


path = CACHE / "us_test_snow_station_selection.json"

path.write_text(
    json.dumps({
        "thresholds": {
            "distance_km": MAX_DISTANCE,
            "elevation_ft": MAX_ELEV_DIFF,
            "temperature_f": MAX_TEMP_DIFF,
            "precipitation_ratio": MAX_PRECIP_RATIO,
        },
        "results": results,
    }, indent=2),
    encoding="utf-8",
)

print(f"\nCache: {path}")