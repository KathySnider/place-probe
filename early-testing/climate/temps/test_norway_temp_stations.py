import os
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from climate.precip import test_norway_prcp as no

auth = (os.environ["FROST_CLIENT_ID"], "")

stations = [
    "SN90450",  # Tromso
    "SN50540",  # Bergen
    "SN15430",  # Boverdal
    "SN16610",  # Fokstugu
    "SN25830",  # Finsevatn
]

for station in stations:
    print(f"\n{station}")

    try:
        payload = no.json_get(
            no.FROST + "/observations/availableTimeSeries/v0.jsonld",
            {
                "sources": station,
                "elements": "mean(air_temperature P1D)",
                "referencetime": "2020-01-01/2021-01-01",
            },
            auth,
        )

        for r in payload["data"]:
            print(
                r.get("sourceId"),
                r.get("timeOffset"),
                r.get("timeResolution"),
                r.get("validFrom"),
                r.get("validTo"),
            )

    except Exception as exc:
        print(f"FAILED: {exc}")