import csv
import math
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common.paths import CACHE_ROOT

CENSUS = CACHE_ROOT / "census" / "washington_places.csv"
OSM = CACHE_ROOT / "osm" / "washington_places.csv"

OUTPUT = CACHE_ROOT / "census" / "washington_osm_matches.csv"

PRIMARY = {"city", "town", "village", "hamlet"}

SECONDARY = {
    "suburb",
    "neighbourhood",
    "quarter",
    "locality",
    "isolated_dwelling",
}


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def normalize(name):
    name = unicodedata.normalize("NFKC", name).casefold()
    return re.sub(r"[\W_]+", " ", name).strip()


def census_key(name):
    name = re.sub(
        r"\s+CDP\s+\([^()]+\)\s*$",
        "",
        name,
        flags=re.IGNORECASE,
    )

    return normalize(name)


def distance_km(lat1, lon1, lat2, lon2):

    lat1, lon1, lat2, lon2 = map(
        math.radians,
        (lat1, lon1, lat2, lon2),
    )

    a = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2)
        * math.sin((lon2 - lon1) / 2) ** 2
    )

    return 6371.0088 * 2 * math.asin(min(1.0, math.sqrt(a)))


census = read_csv(CENSUS)

osm = [
    row for row in read_csv(OSM)
    if row["place"] in PRIMARY | SECONDARY
]

by_name = defaultdict(list)

for row in osm:
    by_name[normalize(row["name"])].append(row)

print(f"Census places: {len(census):,}")
print(f"OSM settlement candidates: {len(osm):,}")

counts = Counter()
results = []
claims = defaultdict(list)

for place in census:

    name = place["place_name"]
    lat = float(place["lat"])
    lon = float(place["lng"])

    def distance(row):
        return distance_km(
            lat, lon,
            float(row["latitude"]),
            float(row["longitude"]),
        )

    candidates = sorted(
        by_name[census_key(name)],
        key=distance,
    )

    if len(candidates) > 1:
        print(f"\nCandidates for {name}:")

        for candidate in candidates:
            print(
                f"  {candidate['osm_id']:12s}"
                f" {candidate['place']:15s}"
                f" {distance(candidate):8.2f} km"
            )

    if len(candidates) == 0:
        status = "No name match"

        # Nearest geographic candidate, for review only.
        selected = min(osm, key=distance)

    else:
        selected = candidates[0]
        d = distance(selected)

        if len(candidates) > 1:
            status = "Ambiguous name"

        elif d > 10:
            status = "Distant name match"

        elif selected["place"] in SECONDARY:
            status = "Secondary place type"

        else:
            status = "Provisional match"

    counts[status] += 1

    if candidates:
        claims[selected["osm_id"]].append(name)

    results.append({
        "geoid": place["geoid"],
        "census_name": name,
        "population": place["population"],
        "census_lat": lat,
        "census_lon": lon,
        "osm_name": selected["name"],
        "osm_id": selected["osm_id"],
        "osm_place": selected["place"],
        "osm_lat": selected["latitude"],
        "osm_lon": selected["longitude"],
        "distance_km": round(distance(selected), 3),
        "name_candidates": len(candidates),
        "status": status,
    })

with OUTPUT.open("w", encoding="utf-8", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=list(results[0]))
    writer.writeheader()
    writer.writerows(results)

print("\nMatching results:")

for status, count in counts.most_common():
    print(f"  {status:25s} {count:5,d}")

print("\nDistant and ambiguous name matches:")

for row in results:
    if row["status"] in (
        "Distant name match",
        "Ambiguous name",
    ):
        print(
            f"{row['census_name']:24s}"
            f" {row['osm_name']:24s}"
            f" {row['distance_km']:7.2f} km"
            f" {row['status']}"
        )

print("\nOSM nodes claimed by multiple Census places:")

for osm_id, names in claims.items():
    if len(names) > 1:
        print(osm_id, names)

print("\nFirst 20 places without name matches:")

unmatched = [
    row for row in results
    if row["status"] == "No name match"
]

for row in unmatched[:20]:
    print(
        f"{row['census_name']:24s}"
        f" nearest: {row['osm_name']:24s}"
        f" {row['distance_km']:7.2f} km"
    )

census_names = {
    census_key(row["place_name"]) for row in census
}

print("\nPrimary OSM places without a Census name match:")

for category in sorted(PRIMARY):

    total = sum(
        row["place"] == category for row in osm
    )

    unmatched_count = sum(
        row["place"] == category
        and normalize(row["name"]) not in census_names
        for row in osm
    )

    print(
        f"  {category:12s}"
        f" {unmatched_count:5,d}/{total:,}"
    )

print(f"\nResults: {OUTPUT}")