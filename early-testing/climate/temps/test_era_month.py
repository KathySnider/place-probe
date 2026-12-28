import requests
import numpy as np
import time

url = "https://archive-api.open-meteo.com/v1/archive"

locations = {
    "Dunstaffnage":    (56.451, -5.439, 3),
    "Braemar":        (57.011, -3.396, 339),
    "Nairn":          (57.593, -3.821, 23),
    "Skagway airport": (59.45383, -135.32769, 7.4),
}

start = time.perf_counter()

for name, (lat, lon, elev) in locations.items():
    print(f"\n{name}", flush=True)

    params = {
        "latitude": lat,
        "longitude": lon,
        "elevation": elev,
        "cell_selection": "land",
        "start_date": "2010-07-01",
        "end_date": "2010-08-01",
        "models": "era5_land",
        "hourly": "temperature_2m",
        "temperature_unit": "fahrenheit",
        "timezone": "GMT",
    }

    for attempt in range(3):
        response = requests.get(
            url, params=params, timeout=180
        )

        if response.status_code != 429:
            break

        print("Rate limit reached. Waiting 65 seconds...")
        time.sleep(65)

    if not response.ok:
        print(response.status_code, response.text)
        continue

    data = response.json()

    print(f"Grid center: {data['latitude']}, {data['longitude']}")
    print(f"Target elevation: {data['elevation']} m")

    hourly = data["hourly"]["temperature_2m"]

    results = {"tasmin": [], "tasmax": []}

    # Each day begins at 06:00 UTC.
    for day in range(31):
        first_hour = day * 24 + 6
        values = hourly[first_hour:first_hour + 24]

        if len(values) != 24 or any(v is None for v in values):
            print(f"Incomplete day: July {day + 1}")
            continue

        results["tasmin"].append(min(values))
        results["tasmax"].append(max(values))

    for var, values in results.items():
        print(f"\n  {var}: {len(values)}/31 days")

        if not values:
            continue

        print(f"  Average: {np.mean(values):.1f} F")

        for label, percentile in [
            ("Minimum", 0),
            ("Q1", 25),
            ("Median", 50),
            ("Q3", 75),
            ("Maximum", 100),
        ]:
            value = np.percentile(values, percentile)
            print(f"  {label}: {value:.1f} F")

print(f"\nTotal elapsed: {time.perf_counter() - start:.1f} sec")