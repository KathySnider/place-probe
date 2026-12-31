import calendar
import time
import requests
from datetime import datetime, timedelta

url = "https://archive-api.open-meteo.com/v1/archive"

locations = {
    "Stampede Pass": (
        47.2767, -121.3372, 1184.0, 1984
    ),
    "Flagstaff Airport": (
        35.14427, -111.66637, 2132.0, 1984
    ),
    "Revelstoke Airport Rd": (
        50.9533, -118.1664, 450.0, 1990
    ),
}

divisors = {
    "precipitation": 25.4,
    "rain": 25.4,
    "snowfall": 2.54,
}

for name, (lat, lon, elev, year) in locations.items():
    print(f"\n{name} - {year}", flush=True)

    params = {
        "latitude": lat,
        "longitude": lon,
        "elevation": elev,
        "start_date": f"{year}-01-01",
        "end_date": f"{year + 1}-01-01",
        "models": "era5",
        "hourly": "precipitation,rain,snowfall",
        "precipitation_unit": "mm",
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

    print(
        f"Grid center: "
        f"{data['latitude']}, {data['longitude']}"
    )
    print(f"Target elevation: {data['elevation']} m")
    print("Units:", data["hourly_units"])

    hourly = data["hourly"]

    monthly = {
        month: {
            element: {"total": 0.0, "valid": 0}
            for element in divisors
        }
        for month in range(1, 13)
    }

    for i, timestamp in enumerate(hourly["time"]):

        # Accumulations represent the preceding hour.
        dt = (
            datetime.fromisoformat(timestamp)
            - timedelta(hours=1)
        )

        if dt.year != year:
            continue

        for element, divisor in divisors.items():

            value = hourly[element][i]

            if value is None:
                continue

            monthly[dt.month][element]["total"] += (
                value / divisor
            )
            monthly[dt.month][element]["valid"] += 1

    print()
    print(
        f"{'Month':<8}"
        f"{'PRCP':>10}"
        f"{'Rain':>10}"
        f"{'Snow SWE':>10}"
        f"{'Snow 7:1':>10}"
    )

    annual_prcp = 0.0
    annual_rain = 0.0
    annual_snow = 0.0

    annual_valid = {
        element: 0 for element in divisors
    }
    annual_expected = 0

    for month in range(1, 13):
        expected = calendar.monthrange(year, month)[1] * 24

        prcp = monthly[month]["precipitation"]["total"]
        rain = monthly[month]["rain"]["total"]
        snow = monthly[month]["snowfall"]["total"]

        swe = snow / 7.0

        print(
            f"{calendar.month_abbr[month]:<8}"
            f"{prcp:>10.2f}"
            f"{rain:>10.2f}"
            f"{swe:>10.2f}"
            f"{snow:>10.2f}"
        )

        for element in divisors:
            valid = monthly[month][element]["valid"]
            annual_valid[element] += valid

            if valid != expected:
                print(
                    f"  Incomplete {element}: "
                    f"{valid}/{expected} hours"
                )

        annual_expected += expected
        annual_prcp += prcp
        annual_rain += rain
        annual_snow += snow

    annual_swe = annual_snow / 7.0

    print(
        f"{'Annual':<8}"
        f"{annual_prcp:>10.2f}"
        f"{annual_rain:>10.2f}"
        f"{annual_swe:>10.2f}"
        f"{annual_snow:>10.2f}"
    )

    print("\nData completeness:")

    for element in divisors:
        print(
            f"  {element}: "
            f"{annual_valid[element]}/{annual_expected} hours"
        )

    print(
        f"\nRain + snowfall SWE: "
        f"{annual_rain + annual_swe:.2f} inches"
    )

    print(
        f"Precipitation balance difference: "
        f"{annual_prcp - annual_rain - annual_swe:.2f} inches"
    )