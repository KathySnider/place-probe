import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from common.paths import FROST_CACHE

import os
import json
import requests
import time

CLIENT_ID = os.environ["FROST_CLIENT_ID"]

URL = "https://frost.met.no/elements/v0.jsonld"

start = time.perf_counter()

print("Fetching Frost element catalog...", flush=True)

response = requests.get(
    URL,
    params={"lang": "en-US"},
    auth=(CLIENT_ID, ""),
    timeout=60
)

print(f"HTTP status: {response.status_code}")

response.raise_for_status()

elements = response.json()["data"]

print(f"Total elements: {len(elements)}")

matches = []

for element in elements:
    content = json.dumps(
        element, ensure_ascii=False
    ).lower()

    if any(word in content for word in (
        "snow", "snø", "sleet"
    )):
        matches.append(element)

matches.sort(key=lambda e: e.get("id", ""))

print(f"Snow-related elements: {len(matches)}")

for element in matches:
    print()
    print("ID:", element.get("id"))
    print("Name:", element.get("name"))
    print("Unit:", element.get("unit"))
    print("Description:", element.get("description"))
    print("Legacy codes:", element.get("oldElementCodes"))
    print("Status:", element.get("status"))

with open(
    FROST_CACHE / "frost_elements.json", "w", encoding="utf-8"
) as f:
    json.dump(
        elements, f, indent=2, ensure_ascii=False
    )

print(f"\nElapsed: {time.perf_counter() - start:.2f} sec")