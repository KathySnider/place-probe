import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common.paths import CACHE_ROOT, GHSL_CACHE
from common.us_test_places import PLACES

CACHE = CACHE_ROOT / "noaa"
RADIUS_KM = 30.0

payload = json.loads(
    (GHSL_CACHE / "us_test_population_centers_2020.json")
    .read_text(encoding="utf-8")
)

centers = payload.get("centers", payload)


def distance_km(lat1, lon1, lat2, lon2):
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)

    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(dlon / 2) ** 2
    )

    return 6371.0088 * 2 * math.asin(
        math.sqrt(min(1.0, a))
    )


stations = []

for line in (CACHE / "inventory_30yr.txt").read_text(
    encoding="utf-8"
).splitlines():

    if not line.strip():
        continue

    stations.append({
        "id": line[0:11].strip(),
        "latitude": float(line[12:20]),
        "longitude": float(line[21:30]),
        "elevation_m": float(line[31:37]),
        "state": line[38:40].strip(),
        "name": line[41:71].strip(),
    })

print(f"Loaded {len(stations):,} NOAA stations")

results = {}

for place in PLACES:

    center = centers[place.name]

    lat = center["latitude"]
    lon = center["longitude"]

    elevation_path = (
        CACHE_ROOT / "usgs"
        / f"{place.geoid}_population.json"
    )

    elevation = json.loads(
        elevation_path.read_text(encoding="utf-8")
    )

    town_ft = float(elevation["response"]["value"])

    nearby = []

    for station in stations:

        distance = distance_km(
            lat, lon,
            station["latitude"],
            station["longitude"],
        )

        if distance > RADIUS_KM:
            continue

        station_ft = (
            station["elevation_m"] / 0.3048
            if station["elevation_m"] != -999.9
            else None
        )

        nearby.append({
            **station,
            "distance_km": distance,
            "elevation_ft": station_ft,
            "elevation_difference_ft": (
                station_ft - town_ft
                if station_ft is not None
                else None
            ),
        })

    nearby.sort(key=lambda s: s["distance_km"])

    results[place.name] = nearby

    print(f"\n{place.name}")
    print(f"Town elevation: {town_ft:.1f} ft")
    print(f"Stations within {RADIUS_KM:.0f} km: {len(nearby)}")

    print(
        f"{'Station ID':12s} {'Name':30s}"
        f" {'Dist km':>8s} {'Elev ft':>9s}"
        f" {'Diff ft':>9s}"
    )

    for s in nearby[:10]:

        elev = s["elevation_ft"]
        diff = s["elevation_difference_ft"]

        elev_text = f"{elev:.0f}" if elev is not None else "N/A"
        diff_text = f"{diff:+.0f}" if diff is not None else "N/A"

        print(
            f"{s['id']:12s} {s['name']:30s}"
            f" {s['distance_km']:8.2f}"
            f" {elev_text:>9s}"
            f" {diff_text:>9s}"
        )

path = CACHE / "us_test_nearby_stations.json"

path.write_text(
    json.dumps(results, indent=2),
    encoding="utf-8",
)

print(f"\nCache: {path}")