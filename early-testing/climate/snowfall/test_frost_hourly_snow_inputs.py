import os
import json
import requests
from collections import Counter

URL = "https://frost.met.no/observations/v0.jsonld"

auth = (os.environ["FROST_CLIENT_ID"], "")

ELEMENTS = [
    "relative_humidity",
    "surface_air_pressure",
    "wind_speed",
]

response = requests.get(
    URL,
    params={
        "sources": "SN90450:0",
        "elements": ",".join(ELEMENTS),
        "referencetime": (
            "2019-12-31T06:00:00Z/"
            "2020-01-01T06:00:00Z"
        ),
        "timeoffsets": "PT0H",
        "timeresolutions": "PT1H",
    },
    auth=auth,
    timeout=60,
)

response.raise_for_status()

records = response.json()["data"]

counts = Counter()
quality = Counter()

for record in records:
    for obs in record["observations"]:
        element = obs["elementId"]
        counts[element] += 1
        quality[(element, obs.get("qualityCode"))] += 1

print("Observation counts:", dict(counts))
print("Quality codes:", dict(quality))

if records:
    print("\nFirst record:")
    print(json.dumps(records[0], indent=2))

    print("\nLast record:")
    print(json.dumps(records[-1], indent=2))