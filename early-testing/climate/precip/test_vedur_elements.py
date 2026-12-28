import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from common.paths import IMO_CACHE

import requests
import json

URL = "https://api.vedur.is/weather/parameters"

response = requests.get(
    URL,
    params={
        "url": "/observations/synop/day",
        "locale": "en"
    },
    timeout=30
)

print(f"HTTP status: {response.status_code}")

if not response.ok:
    print(response.text)

response.raise_for_status()

data = response.json()

with open(
    IMO_CACHE / "vedur_elements.json", "w", encoding="utf-8"
) as f:
    json.dump(data, f, indent=2, ensure_ascii=False)

print(json.dumps(data, indent=2, ensure_ascii=False))