import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from common.paths import SENORGE_CACHE

import json
from pathlib import Path

import requests

URL = "https://gts.nve.no/api/GridTimeSeries/Themes/json"

print("Fetching seNorge variable inventory...")

response = requests.get(URL, timeout=60)

print(f"HTTP status: {response.status_code}")

if not response.ok:
    print(response.text[:2000])

response.raise_for_status()

themes = response.json()

print(f"Total themes: {len(themes)}")

for theme in themes:
    print(
        f"{theme.get('Name', ''):<20} "
        f"{theme.get('FirstDateInTimeSerie', ''):<22} "
        f"{theme.get('HumanReadableUnit', ''):<10} "
        f"{theme.get('TimeResolutionInMinutes', '')!s:<6} "
        f"{theme.get('Fullname', '')}"
    )

output = SENORGE_CACHE / "senorge_elements.json"

output.write_text(
    json.dumps(themes, indent=2, ensure_ascii=False),
    encoding="utf-8",
)

print(f"\nInventory saved: {output.name}")