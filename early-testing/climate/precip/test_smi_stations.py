import requests
from datetime import datetime, timezone, timedelta

BASE = (
    "https://opendata-download-metobs.smhi.se"
    "/api/version/latest/parameter"
)

PARAMETERS = {
    8: "Snow depth",
    5: "Daily precipitation",
    2: "Daily mean temperature",
}

TOWNS = ["kiruna", "östersund", "stockholm"]

inventories = {}

def format_date(value):
    if value is None:
        return "Unknown"

    epoch = datetime(1970, 1, 1, tzinfo=timezone.utc)

    return (
        epoch + timedelta(milliseconds=value)
    ).strftime("%Y-%m-%d")


for parameter, description in PARAMETERS.items():
    response = requests.get(
        f"{BASE}/{parameter}.json",
        timeout=60,
    )

    response.raise_for_status()

    stations = response.json()["station"]

    inventories[parameter] = {
        str(s["key"]): s for s in stations
    }

    print(f"\n{description}: {len(stations)} stations")

    for station in stations:
        name = station["name"]

        if any(town in name.casefold() for town in TOWNS):
            print(
                f"  {station['key']:>8} "
                f"{name:30} "
                f"{format_date(station.get('from'))} to "
                f"{format_date(station.get('to'))}"
            )

common = set.intersection(
    *(set(inventory) for inventory in inventories.values())
)

print("\nStations reporting all three parameters:")

for key in sorted(common):
    station = inventories[8][key]

    if any(
        town in station["name"].casefold()
        for town in TOWNS
    ):
        print(f"\n{key}: {station['name']}")
        print(
            f"  Coordinates: "
            f"{station.get('latitude')}, "
            f"{station.get('longitude')}"
        )

        for parameter, description in PARAMETERS.items():
            metadata = inventories[parameter][key]

            print(
                f"  {description:24} "
                f"{format_date(metadata.get('from'))} to "
                f"{format_date(metadata.get('to'))}"
            )