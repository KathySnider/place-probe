import requests
import math
import time
import calendar

url = "https://archive-api.open-meteo.com/v1/archive"

# latitude, longitude, elevation (m), year, observed snow (in)
locations = {
    "Stampede Pass": (
        47.2767, -121.3372, 1184, 1984, 566.26
    ),
    "Flagstaff Airport": (
        35.14427, -111.66637, 2132, 1984, 50.71
    ),
    "Revelstoke Airport Rd": (
        50.9533, -118.1664, 450, 1990, 240.71
    ),
}


def snow_density(temp_c, wind_ms):
    density = 109 + 6 * temp_c + 26 * math.sqrt(wind_ms)
    return max(50, min(450, density))


def valid_number(value):
    return (
        isinstance(value, (int, float))
        and math.isfinite(value)
    )


for name, (lat, lon, elev, year, observed) in locations.items():

    print(f"\n{name} - {year}", flush=True)
    start = time.perf_counter()

    params = {
        "latitude": lat,
        "longitude": lon,
        "elevation": elev,
        "start_date": f"{year}-01-01",
        "end_date": f"{year + 1}-01-01",
        "models": "era5",
        "hourly": "snowfall,temperature_2m,wind_speed_10m",
        "temperature_unit": "celsius",
        "wind_speed_unit": "ms",
        "precipitation_unit": "mm",
        "timezone": "GMT",
    }

    for attempt in range(3):
        response = requests.get(
            url, params=params, timeout=180
        )

        if response.status_code != 429:
            break

        print("Rate limited. Waiting 65 seconds...")
        time.sleep(65)

    if not response.ok:
        print(response.status_code, response.text)
        continue

    data = response.json()

    print(f"Grid center: {data['latitude']}, {data['longitude']}")
    print(f"Target elevation: {data['elevation']} m")
    print(f"Units: {data['hourly_units']}")

    hourly = data["hourly"]

    total_swe_mm = 0
    total_variable_mm = 0

    valid_hours = 0
    snow_hours = 0
    ratios = []

    first = f"{year}-01-01T00:00"
    last = f"{year + 1}-01-01T00:00"

    for timestamp, snow_cm, temp_c, wind_ms in zip(
        hourly["time"],
        hourly["snowfall"],
        hourly["temperature_2m"],
        hourly["wind_speed_10m"],
    ):

        # Snowfall is accumulated over the preceding hour.
        if not first < timestamp <= last:
            continue

        if not all(
            valid_number(v)
            for v in (snow_cm, temp_c, wind_ms)
        ):
            continue

        if snow_cm < 0 or wind_ms < 0:
            continue

        valid_hours += 1

        if snow_cm == 0:
            continue

        snow_hours += 1

        # Reverse Open-Meteo's 7:1 conversion.
        swe_mm = snow_cm * 10 / 7

        density = snow_density(temp_c, wind_ms)
        slr = 1000 / density

        total_swe_mm += swe_mm
        total_variable_mm += swe_mm * slr
        ratios.append(slr)

    expected = (366 if calendar.isleap(year) else 365) * 24

    print(f"Valid hours: {valid_hours}/{expected}")
    print(f"Snowfall hours: {snow_hours}")

    if valid_hours != expected:
        print("WARNING: Incomplete hourly data")

    print(f"\nObserved snowfall: {observed:.2f} inches")
    print(f"Model snowfall SWE: {total_swe_mm / 25.4:.2f} inches")

    print("\nEstimated snowfall:")

    for ratio in (7, 10, 15):
        snowfall = total_swe_mm * ratio / 25.4
        error = 100 * (snowfall - observed) / observed

        print(
            f"  {ratio}:1 ratio: "
            f"{snowfall:.2f} inches ({error:+.1f}%)"
        )

    variable_snow = total_variable_mm / 25.4
    error = 100 * (variable_snow - observed) / observed

    print(
        f"  Variable ratio: "
        f"{variable_snow:.2f} inches ({error:+.1f}%)"
    )

    if total_swe_mm > 0:
        effective_slr = total_variable_mm / total_swe_mm
        implied_slr = observed * 25.4 / total_swe_mm

        print(f"\nEffective modeled SLR: {effective_slr:.2f}:1")
        print(f"Observed implied SLR: {implied_slr:.2f}:1")
        print(f"Minimum modeled SLR: {min(ratios):.2f}:1")
        print(f"Maximum modeled SLR: {max(ratios):.2f}:1")

    print(f"Elapsed: {time.perf_counter() - start:.2f} sec")