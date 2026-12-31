import requests
import time
import calendar
import statistics
from collections import defaultdict

url = "https://archive-api.open-meteo.com/v1/archive"

comparison_years = {
    "Sapporo": [
        y for y in range(1981, 2011) if y != 2006
    ],
    "Kyoto": list(range(1981, 2011)),
}

# Latitude, longitude, elevation (meters)
locations = {
    "Sapporo": (43.060000, 141.328333, None),
    "Kyoto":   (35.013333, 135.731667, None),
}

for name, (lat, lon, elev) in locations.items():
    print(f"\n{name}", flush=True)

    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": "1981-01-01",
        "end_date": "2010-12-31",
        "daily": "snowfall_sum",
        "models": "era5",
        "precipitation_unit": "mm",
        "cell_selection": "land",
        "timezone": "auto",
    }

    if elev is not None:
        params["elevation"] = elev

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

    values = data["daily"]["snowfall_sum"]
    valid = [v for v in values if v is not None]
    
    print("Units:", data["daily_units"])
    print("Total raw snowfall:", sum(valid))
    print("Annual raw snowfall:", sum(valid) / 30)
    print("Maximum daily snowfall:", max(valid))
    print("Days with snowfall:", sum(v > 0 for v in valid))
    print(f"Valid days: {len(valid)}/10957")

    if len(valid) == 10957:
        annual_inches = sum(valid) / 30 / 2.54
        print(f"Annual snowfall: {annual_inches:.2f} in/year")
    else:
        print(f"Incomplete data: {len(valid)}/10957 days")


    annual = defaultdict(list)
    if name not in comparison_years:
        continue

    for date, value in zip(data["daily"]["time"], values):
        year = int(date[:4])

        if year in comparison_years[name] and value is not None:
            annual[year].append(value)

    totals = []

    for year in comparison_years[name]:
        expected = 365 + calendar.isleap(year)
        vals = annual[year]

        if len(vals) == expected:
            inches = sum(vals) / 2.54
            totals.append(inches)
            print(f"{year}: {inches:.2f} inches")
        else:
            print(f"{year}: incomplete data")

    if totals:
        print(f"Complete years: {len(totals)}")
        print(f"Matched annual average: {statistics.mean(totals):.2f} inches")

        
