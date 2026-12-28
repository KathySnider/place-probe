import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from common.paths import FROST_CACHE

import os
import math
import time
import json

from pathlib import Path

import requests

FROST = "https://frost.met.no"
CLIENT_ID = os.environ["FROST_CLIENT_ID"]

# Approximate town-center coordinates: latitude, longitude
TOWNS = {
    "Bergen":      (60.3913, 5.3221),
    "Lillehammer": (61.1153, 10.4662),
    "Roros":       (62.5756, 11.3842),
    "Kirkenes":    (69.7269, 30.0458),
}

ELEMENTS = {
    "Fresh snowfall":
        "over_time(thickness_of_snowfall_amount P1D)",
    "Snow depth":
        "surface_snow_thickness",
}

START = "1981-01-01"
END = "2020-12-31"

NEAREST_COUNT = 8

session = requests.Session()
session.auth = (CLIENT_ID, "")

started = time.perf_counter()


def distance_km(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(
        math.radians, [lat1, lon1, lat2, lon2]
    )

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1)
        * math.cos(lat2)
        * math.sin(dlon / 2) ** 2
    )

    return 6371 * 2 * math.asin(
        min(1, math.sqrt(a))
    )


def get_data(endpoint, params):
    response = session.get(
        f"{FROST}/{endpoint}",
        params=params,
        timeout=90,
    )

    if response.status_code in (404, 412):
        print(
            f"  HTTP {response.status_code}: "
            f"No matching data returned"
        )
        return []

    if not response.ok:
        print(f"HTTP status: {response.status_code}")
        print(response.text[:1500])

    response.raise_for_status()

    result = response.json()
    data = result.get("data", [])

    total = result.get("totalItemCount")

    if total is not None and total > len(data):
        print(
            f"  WARNING: Received {len(data)} "
            f"of {total} records"
        )

    return data


def find_stations(lat, lon, element):
    return get_data(
        "sources/v0.jsonld",
        {
            "geometry": f"nearest(POINT({lon} {lat}))",
            "nearestmaxcount": NEAREST_COUNT,
            "elements": element,
            "validtime": f"{START}/{END}",
            "types": "SensorSystem",
        },
    )


def get_inventory(stations, element):
    if not stations:
        return []

    ids = ",".join(
        f"{station['id']}:0"
        for station in stations
    )

    return get_data(
        "observations/availableTimeSeries/v0.jsonld",
        {
            "sources": ids,
            "elements": element,
            "timeresolutions": "P1D",
            "timeoffsets": "PT6H",
        },
    )


def get_ranges(inventory, station_id):
    ranges = []

    for series in inventory:
        source = series["sourceId"].split(":")[0]

        if source != station_id:
            continue

        start = series["validFrom"][:10]

        end = (
            series.get("validTo") or "present"
        )[:10]

        if start <= END and (
            end == "present" or end >= START
        ):
            ranges.append((start, end))

    return sorted(set(ranges))


def spans_period(ranges, start, end):
    return any(
        first <= start
        and (last == "present" or last >= end)
        for first, last in ranges
    )


results = []

for town, (lat, lon) in TOWNS.items():
    print(f"\n{'=' * 65}")
    print(f"{town}: {lat}, {lon}")

    for label, element in ELEMENTS.items():
        print(f"\n{label}")

        stations = find_stations(lat, lon, element)

        print(f"Nearby stations returned: {len(stations)}")

        inventory = get_inventory(stations, element)

        print(f"Daily PT6H time series: {len(inventory)}")

        candidates = []

        for station in stations:
            coords = (
                station.get("geometry", {})
                .get("coordinates", [])
            )

            if len(coords) < 2:
                continue

            slon, slat = coords[:2]

            distance = distance_km(
                lat, lon, slat, slon
            )

            ranges = get_ranges(
                inventory, station["id"]
            )

            candidate = {
                "town": town,
                "element": label,
                "station": station["id"],
                "name": station.get("name"),
                "latitude": slat,
                "longitude": slon,
                "distance_km": round(distance, 2),
                "elevation_m": station.get("masl"),
                "ranges": ranges,
                "spans_1981_2010": spans_period(
                    ranges,
                    "1981-01-01",
                    "2010-12-31",
                ),
                "spans_1991_2020": spans_period(
                    ranges,
                    "1991-01-01",
                    "2020-12-31",
                ),
            }

            candidates.append(candidate)

        candidates.sort(
            key=lambda c: c["distance_km"]
        )

        for candidate in candidates:
            print(
                f"\n  {candidate['station']} "
                f"{candidate['name']}"
            )

            print(
                f"    Distance: "
                f"{candidate['distance_km']:.2f} km"
                f"  Elevation: "
                f"{candidate['elevation_m']} m"
            )

            print(
                f"    Coordinates: "
                f"{candidate['latitude']}, "
                f"{candidate['longitude']}"
            )

            if not candidate["ranges"]:
                print("    No matching historical series")

            for first, last in candidate["ranges"]:
                print(f"    Coverage: {first} to {last}")

            print(
                f"    Spans 1981-2010: "
                f"{candidate['spans_1981_2010']}"
            )

            print(
                f"    Spans 1991-2020: "
                f"{candidate['spans_1991_2020']}"
            )

        results.extend(candidates)

output = FROST_CACHE / "frost_nearby_stations.json"

output.write_text(
    json.dumps(results, indent=2, ensure_ascii=False),
    encoding="utf-8",
)

print(f"\nInventory saved: {output.name}")

print(
    f"Elapsed: "
    f"{time.perf_counter() - started:.2f} sec"
)