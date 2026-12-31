import csv
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from common.paths import CACHE_ROOT

CACHE = CACHE_ROOT / "noaa"
NORMALS = CACHE / "normals_1991-2020_v1.0.1"


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


inventory = {}

for line in (
    NORMALS / "mly_inventory_30yr.txt"
).read_text(encoding="utf-8").splitlines():

    fields = line.split(maxsplit=5)

    if len(fields) < 6:
        continue

    station, lat, lon, elev, state, name = fields

    inventory[station] = {
        "latitude": float(lat),
        "longitude": float(lon),
        "elevation_ft": float(elev) / 0.3048,
        "name": name.strip(),
    }

stations = []
missing_metadata = []

for row in read_csv(
    NORMALS / "sea-snow-normal-custom-30yr.csv"
):

    station = row["GHCN_ID"]

    snow = float(row["ANN-SNOW-NORMAL"])
    flag = row["comp_flag_ANN-SNOW-NORMAL"].strip()
    meas = row["meas_flag_ANN-SNOW-NORMAL"].strip()

    if snow < 0 or flag not in {"S", "P"}:
        continue

    if meas not in {"", "X"}:
        continue

    if station not in inventory:
        missing_metadata.append(station)
        continue

    stations.append({
        "station": station,
        **inventory[station],
        "snow_in": snow,
        "flag": flag,
        "years": int(row["years_ANN-SNOW-NORMAL"]),
    })

print(f"Snowfall stations: {len(stations):,}")
print(f"Missing metadata: {len(missing_metadata):,}")

latitudes = np.radians([
    s["latitude"] for s in stations
])

longitudes = np.radians([
    s["longitude"] for s in stations
])

standard = np.array([
    s["flag"] == "S" for s in stations
])


def distances(lat, lon):

    lat = np.radians(lat)
    lon = np.radians(lon)

    a = (
        np.sin((latitudes - lat) / 2) ** 2
        + np.cos(lat) * np.cos(latitudes)
        * np.sin((longitudes - lon) / 2) ** 2
    )

    return 6371.0088 * 2 * np.arcsin(
        np.sqrt(np.clip(a, 0, 1))
    )


census = read_csv(
    CACHE_ROOT / "census" / "washington_places.csv"
)

matches = {
    row["geoid"]: row
    for row in read_csv(
        CACHE_ROOT / "census"
        / "washington_boundary_matches_2020.csv"
    )
}

osm = {
    row["osm_id"]: row
    for row in read_csv(
        CACHE_ROOT / "osm" / "washington_places.csv"
    )
}

centers = {
    row["geoid"]: row
    for row in read_csv(
        CACHE_ROOT / "ghsl"
        / "wa_boundary_population_centers_2020.csv"
    )
}

results = []

for place in census:

    geoid = place["geoid"]

    if geoid in centers:
        center = centers[geoid]
        lat = float(center["latitude"])
        lon = float(center["longitude"])
        method = "Population center"

    elif matches[geoid]["status"] == "Unique name inside":

        node = osm[matches[geoid]["matching_osm_ids"]]
        lat = float(node["latitude"])
        lon = float(node["longitude"])
        method = "Verified OSM"

    else:
        lat = float(place["lat"])
        lon = float(place["lng"])
        method = "Census fallback"

    d = distances(lat, lon)

    nearest = int(np.argmin(d))

    nearest_standard = int(np.argmin(
        np.where(standard, d, np.inf)
    ))

    s = stations[nearest]
    ss = stations[nearest_standard]

    results.append({
        "geoid": geoid,
        "name": place["place_name"],
        "latitude": lat,
        "longitude": lon,
        "location_method": method,
        "nearest_station": s["station"],
        "nearest_distance_km": round(float(d[nearest]), 3),
        "nearest_snow_in": s["snow_in"],
        "nearest_flag": s["flag"],
        "nearest_years": s["years"],
        "standard_station": ss["station"],
        "standard_distance_km": round(
            float(d[nearest_standard]), 3
        ),
        "standard_snow_in": ss["snow_in"],
        "standard_years": ss["years"],
        "stations_within_30km": int((d <= 30).sum()),
    })

print("\nWashington snowfall station proximity:")

print(
    f"{'Radius':>8s}"
    f" {'Any P/S':>10s}"
    f" {'Standard':>10s}"
)

for radius in [5, 10, 20, 30, 50]:

    any_count = sum(
        r["nearest_distance_km"] <= radius
        for r in results
    )

    standard_count = sum(
        r["standard_distance_km"] <= radius
        for r in results
    )

    print(
        f"{radius:6d}km"
        f" {any_count:5d}/{len(results)}"
        f" {standard_count:5d}/{len(results)}"
    )

print("\nLocation methods:")

for method in sorted({
    r["location_method"] for r in results
}):
    print(
        method,
        sum(
            r["location_method"] == method
            for r in results
        ),
    )

print("\nPlaces without a snowfall station within 30 km:")

for r in results:
    if r["nearest_distance_km"] > 30:
        print(
            f"{r['name']:25s}"
            f" {r['nearest_distance_km']:6.1f} km"
        )

path = CACHE / "washington_snow_station_coverage.csv"

with path.open("w", encoding="utf-8", newline="") as f:
    writer = csv.DictWriter(
        f, fieldnames=list(results[0])
    )
    writer.writeheader()
    writer.writerows(results)

print(f"\nCache: {path}")