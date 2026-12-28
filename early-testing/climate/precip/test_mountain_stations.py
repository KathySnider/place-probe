import os
from collections import Counter
from datetime import date

import test_norway_prcp as no

auth = (os.environ["FROST_CLIENT_ID"], "")

STATIONS = [
    "SN15430",
    "SN16610",
    "SN46510",
    "SN25830",
]

start = date(2020, 1, 1)
end = date(2020, 12, 31)

for station in STATIONS:
    print(f"\n{station}")

    try:
        no.station_info(station, auth)

        frost, quality = no.get_frost(
            station, start, end, auth
        )

        print(f"Valid days: {len(frost)}/366")
        print(f"Precipitation: {sum(frost.values()) / 25.4:.2f} in")
        print(f"Quality codes: {dict(Counter(quality.values()))}")

    except Exception as exc:
        print(f"FAILED: {exc}")