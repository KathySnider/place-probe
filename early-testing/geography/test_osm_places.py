import csv
import sys
import time
from collections import Counter
from pathlib import Path

import osmium

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.paths import CACHE_ROOT

CACHE = CACHE_ROOT / "osm"
SOURCE = CACHE / "washington-latest.osm.pbf"
OUTPUT = CACHE / "washington_places.csv"


class PlaceHandler(osmium.SimpleHandler):

    def __init__(self):
        super().__init__()
        self.places = []
        self.counts = Counter()

    def node(self, n):

        place = n.tags.get("place")
        name = n.tags.get("name")

        if not place or not name:
            return

        if not n.location.valid():
            return

        self.counts[place] += 1

        self.places.append({
            "osm_id": n.id,
            "name": name,
            "place": place,
            "latitude": n.location.lat,
            "longitude": n.location.lon,
            "population": n.tags.get("population", ""),
            "wikidata": n.tags.get("wikidata", ""),
        })


if __name__ == "__main__":

    start = time.perf_counter()

    handler = PlaceHandler()

    print(f"Reading {SOURCE.name}...", flush=True)

    handler.apply_file(str(SOURCE))

    print("\nNamed place nodes:")

    for category, count in handler.counts.most_common():
        print(f"  {category:22s} {count:8,d}")

    print(f"\nTotal: {len(handler.places):,}")

    print("\nKnown places:")

    for place in handler.places:
        if place["name"] in (
            "Roslyn", "Leavenworth", "Vancouver"
        ):
            print(place)

    fields = [
        "osm_id", "name", "place",
        "latitude", "longitude",
        "population", "wikidata",
    ]

    with OUTPUT.open(
        "w", encoding="utf-8", newline=""
    ) as f:

        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(handler.places)

    print(f"\nCache: {OUTPUT}")
    print(f"Elapsed: {time.perf_counter() - start:.1f} sec")