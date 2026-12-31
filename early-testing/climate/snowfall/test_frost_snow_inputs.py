import os
import requests

URL = "https://frost.met.no/observations/availableTimeSeries/v0.jsonld"

auth = (os.environ["FROST_CLIENT_ID"], "")

STATION = "SN90450"

ELEMENTS = [
    "air_temperature",
    "sum(precipitation_amount PT1H)",
]

for element in ELEMENTS:

    print(f"\n{element}")

    response = requests.get(
        URL,
        params={
            "sources": STATION,
            "elements": element,
        },
        auth=auth,
        timeout=60,
    )

    if not response.ok:
        print(f"HTTP {response.status_code}")
        continue

    for record in response.json()["data"]:
        if record.get("validFrom", "") >= "2021-01-01":
            continue
        if (record.get("validTo") or "9999") <= "2020-01-01":
            continue
        print(
            record.get("sourceId"),
            record.get("timeOffset"),
            record.get("timeResolution"),
            record.get("validFrom"),
            record.get("validTo"),
        )