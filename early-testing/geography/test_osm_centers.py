import json
import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.paths import OSM_CACHE

URL = "https://overpass-api.de/api/interpreter"

PLACES = {
    "0423620": ("Flagstaff", 35.185212, -111.620698),
    "0680588": ("Truckee", 39.350548, -120.193943),
    "0876795": ("Telluride", 37.940233, -107.818152),
    "2651900": ("Marquette", 46.550698, -87.395833),
    "2717000": ("Duluth", 46.774458, -92.134135),
    "3825700": ("Fargo", 46.864700, -96.829080),
    "4105800": ("Bend", 44.056683, -121.307991),
    "5338845": ("Leavenworth", 47.594704, -120.663913),
    "5360055": ("Roslyn", 47.270030, -121.141205),
}

RADIUS = 0.5

OSM_CACHE.mkdir(parents=True, exist_ok=True)
CACHE = OSM_CACHE / "us_test_place_nodes.json"

query = "[out:json][timeout:90];\n(\n"

for name, lat, lon in PLACES.values():
    bbox = (
        lat - RADIUS,
        lon - RADIUS,
        lat + RADIUS,
        lon + RADIUS,
    )

    query += (
        f'node["name"="{name}"]["place"]'
        f'({",".join(map(str, bbox))});\n'
    )

query += ");\nout body;"

if CACHE.exists():
    data = json.loads(CACHE.read_text(encoding="utf-8"))
    print("Cached")
else:
    response = requests.post(
        URL,
        data={"data": query},
        headers={
            "User-Agent": (
                "PlaceProbe/0.1 "
                "(+https://github.com/KathySnider/place-probe)"
            ),
            "Accept": "application/json",
        },
        timeout=120,
    )
    response.raise_for_status()
    data = response.json()

    if "remark" in data:
        raise RuntimeError(data["remark"])

    CACHE.write_text(
        json.dumps(data, indent=2),
        encoding="utf-8",
    )
    print("Fetched")

print(
    f"\n{'GEOID':8s} {'Town':14s} {'OSM ID':>12s}"
    f" {'Place':12s} {'Latitude':>12s} {'Longitude':>12s}"
)

for geoid, (name, lat, lon) in PLACES.items():

    candidates = [
        e for e in data["elements"]
        if e["tags"].get("name") == name
        and abs(e["lat"] - lat) <= RADIUS
        and abs(e["lon"] - lon) <= RADIUS
    ]

    if not candidates:
        print(f"{geoid:8s} {name:14s} NO MATCH")
        continue

    for e in candidates:
        print(
            f"{geoid:8s} {name:14s} {e['id']:12d}"
            f" {e['tags']['place']:12s}"
            f" {e['lat']:12.6f} {e['lon']:12.6f}"
        )

print(f"\nCache: {CACHE}")