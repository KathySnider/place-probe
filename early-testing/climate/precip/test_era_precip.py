import requests
import time

url = "https://archive-api.open-meteo.com/v1/archive"

locations = {
    "Death Valley NP": (36.46263, -116.8672, -59.1),
    "Sedom":          (31.0306, 35.3919, -388.0),
}

for name, (lat, lon, elev) in locations.items():
    print(f"\n{name}", flush=True)

    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": "1981-01-01",
        "end_date": "2010-12-31",
        "models": "era5",
        "daily": "precipitation_sum",
        "precipitation_unit": "mm",
        "elevation": elev,
        "cell_selection": "land",
        "timezone": "auto",
    }

    for attempt in range(3):
        response = requests.get(url, params=params, timeout=180)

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

    values = data["daily"]["precipitation_sum"]
    valid = [v for v in values if v is not None]

    if len(valid) == 10957:
        annual_inches = sum(valid) / 30 / 25.4
        print(f"Annual precipitation: {annual_inches:.2f} in/year")
    else:
        print(f"Incomplete data: {len(valid)}/10957 days")