
from pathlib import Path

import requests

BASE = (
    "https://opendata-download-metobs.smhi.se"
    "/api/version/latest/parameter"
)

STATIONS = {
    "Kiruna Airport": 180940,
    "Ostersund-Froson Airport": 134110,
    "Stockholm-Observatoriekullen": 98210,
}

PARAMETERS = {
    8: "snow_depth",
    5: "precipitation",
    2: "temperature",
}

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from common.paths import SMHI_STATION_CACHE

CACHE = SMHI_STATION_CACHE
CACHE.mkdir(exist_ok=True)

for name, station in STATIONS.items():
    for parameter, variable in PARAMETERS.items():

        path = CACHE / f"{station}_{variable}.csv"

        print(f"\n{name} - {variable}")

        if not path.exists():
            url = (
                f"{BASE}/{parameter}/station/{station}"
                "/period/corrected-archive/data.csv"
            )

            response = requests.get(url, timeout=120)
            response.raise_for_status()

            path.write_bytes(response.content)

        text = path.read_text(encoding="utf-8-sig")

        print(f"File size: {path.stat().st_size:,} bytes")
        print(f"Records and headers: {len(text.splitlines()):,}")
        print("\n".join(text.splitlines()[:15]))

print(f"\nArchives saved in: {CACHE}")
