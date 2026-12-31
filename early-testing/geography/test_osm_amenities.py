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
OUTPUT = CACHE / "washington_amenities.csv"

FEATURES = {
    "amenity": {
        "restaurant", "cafe", "fast_food",
        "library", "pharmacy", "pub",
        "bank", "post_office",
        "clinic", "doctors", "hospital",
    },
    "shop": {
        "supermarket", "grocery", "convenience",
        "bakery", "greengrocer", "department_store",
    },
    "leisure": {
        "park", "playground", "garden",
        "sports_centre",
    },
}


class AmenityHandler(osmium.SimpleHandler):

    def __init__(self):
        super().__init__()
        self.counts = Counter()
        self.records = []

    def process(self, obj, obj_type):

        for key, values in FEATURES.items():

            value = obj.tags.get(key)

            if value not in values:
                continue

            self.counts[key, value, obj_type] += 1

            # Only nodes have direct coordinates.
            lat = lon = ""

            if obj_type == "node":
                if obj.location.valid():
                    lat = obj.location.lat
                    lon = obj.location.lon

            self.records.append({
                "osm_type": obj_type,
                "osm_id": obj.id,
                "key": key,
                "category": value,
                "name": obj.tags.get("name", ""),
                "latitude": lat,
                "longitude": lon,
            })

    def node(self, n):
        self.process(n, "node")

    def way(self, w):
        self.process(w, "way")

    def relation(self, r):
        self.process(r, "relation")


if __name__ == "__main__":

    start = time.perf_counter()

    handler = AmenityHandler()

    print(f"Reading {SOURCE.name}...", flush=True)

    handler.apply_file(str(SOURCE))

    print(
        f"\n{'Category':24s} {'Nodes':>8s}"
        f" {'Ways':>8s} {'Relations':>10s} {'Total':>8s}"
    )

    for key, values in FEATURES.items():

        for value in sorted(values):

            counts = [
                handler.counts[key, value, t]
                for t in ("node", "way", "relation")
            ]

            print(
                f"{value:24s}"
                f" {counts[0]:8,d}"
                f" {counts[1]:8,d}"
                f" {counts[2]:10,d}"
                f" {sum(counts):8,d}"
            )

    fields = [
        "osm_type", "osm_id", "key",
        "category", "name", "latitude", "longitude",
    ]

    with OUTPUT.open(
        "w", encoding="utf-8", newline=""
    ) as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(handler.records)

    print(f"\nTotal feature records: {len(handler.records):,}")
    print(f"Cache: {OUTPUT}")
    print(f"Cache size: {OUTPUT.stat().st_size:,} bytes")
    print(f"Elapsed: {time.perf_counter() - start:.1f} sec")