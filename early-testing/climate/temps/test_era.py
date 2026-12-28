import requests
import statistics

url = "https://archive-api.open-meteo.com/v1/archive"

locations = {
    "Dunstaffnage": (56.451, -5.439, 3),
    "Braemar":     (57.011, -3.396, 339),
    "Nairn":       (57.593, -3.821, 23),
}

for name, (lat, lon, elev) in locations.items():
    print(f"\n{name}", flush=True)

    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": "1981-01-01",
        "end_date": "2010-12-31",
        "models": "era5_land",
        "daily": "temperature_2m_min,temperature_2m_max",
        "temperature_unit": "fahrenheit",
        "timezone": "auto",
        "elevation": elev,
        "cell_selection": "land",
    }

    response = requests.get(url, params=params, timeout=180)

    if not response.ok:
        print(response.status_code, response.text)
        continue

    data = response.json()
    daily = data["daily"]

    january = []
    july = []

    for date, tmin, tmax in zip(
        daily["time"],
        daily["temperature_2m_min"],
        daily["temperature_2m_max"]
    ):
        month = date[5:7]

        if month == "01" and tmin is not None:
            january.append(tmin)

        if month == "07" and tmax is not None:
            july.append(tmax)

    print(
        f"Grid center: {data['latitude']}, "
        f"{data['longitude']}"
    )
    print(f"Grid elevation: {data.get('elevation')} m")

    if january:
        print(
            f"January avg low: {statistics.mean(january):.1f} F "
            f"({len(january)}/930 days)"
        )
    else:
        print("January: NoData")

    if july:
        print(
            f"July avg high: {statistics.mean(july):.1f} F "
            f"({len(july)}/930 days)"
        )
    else:
        print("July: NoData")