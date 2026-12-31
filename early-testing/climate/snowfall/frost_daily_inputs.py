import json
import math
import sys

from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from statistics import mean

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from common.paths import FROST_CACHE

CACHE = FROST_CACHE / "hourly_snow_inputs"

ACCEPTED_QUALITY = {0, 1}
MIN_HOURS = 23

ELEMENTS = {
    "relative_humidity": ("percent", 2),
    "surface_air_pressure": ("hPa", 2),
    "wind_speed": ("m/s", 10),
}


def load_daily_inputs(year, station):

    hourly = defaultdict(lambda: defaultdict(dict))

    for month in range(1, 13):

        path = CACHE / f"{station}_{year}-{month:02d}.json"
        payload = json.loads(path.read_text(encoding="utf-8"))

        for record in payload["data"]:

            timestamp = datetime.fromisoformat(
                record["referenceTime"]
            )

            # Label by the ending date of the 06-06 UTC day.
            day = (timestamp + timedelta(hours=18)).date()

            for obs in record["observations"]:

                element = obs["elementId"]

                if element not in ELEMENTS:
                    continue

                if obs.get("qualityCode") not in ACCEPTED_QUALITY:
                    continue

                unit, height = ELEMENTS[element]

                if obs["unit"] != unit:
                    raise ValueError(f"Unexpected unit: {obs}")

                if obs.get("level", {}).get("value") != height:
                    raise ValueError(f"Unexpected height: {obs}")

                value = float(obs["value"])

                if not math.isfinite(value):
                    continue

                if element == "relative_humidity":
                    if not 0 <= value <= 100:
                        continue

                elif element == "wind_speed":
                    if value < 0:
                        continue

                elif element == "surface_air_pressure":
                    if value <= 0:
                        continue

                series = hourly[day][element]

                if timestamp in series:
                    raise ValueError(
                        f"Duplicate: {timestamp}, {element}"
                    )

                series[timestamp] = value

    daily = {}

    for day, series in sorted(hourly.items()):

        counts = {
            element: len(series[element])
            for element in ELEMENTS
        }

        if min(counts.values()) < MIN_HOURS:
            print(f"Insufficient coverage: {day}: {counts}")
            continue

        daily[day] = {
            "rh": mean(
                series["relative_humidity"].values()
            ) / 100.0,

            "pressure": mean(
                series["surface_air_pressure"].values()
            ),

            "wind": mean(
                series["wind_speed"].values()
            ),

            "counts": counts,
        }

    return daily


if __name__ == "__main__":

    daily = load_daily_inputs(2020, "SN90450")

    print(f"\nValid days: {len(daily)}/366")

    for key in ("rh", "pressure", "wind"):

        values = [row[key] for row in daily.values()]

        if values:
            print(
                f"{key:10s}: "
                f"min={min(values):.3f}, "
                f"mean={mean(values):.3f}, "
                f"max={max(values):.3f}"
            )

    print("\nDays with fewer than 24 accepted hours:")

    for day, row in daily.items():
        if min(row["counts"].values()) < 24:
            print(day, row["counts"])

    if daily:
        print("\nFirst day:", min(daily), daily[min(daily)])
        print("Last day:", max(daily), daily[max(daily)])