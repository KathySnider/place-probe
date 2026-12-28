import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from common.paths import CHELSA_CACHE

import calendar
import csv
import math
import time

from pathlib import Path

import numpy as np
import rasterio

base_url = "https://zhc-c.s3.cloud.switch.ch"

cache_path = CHELSA_CACHE / "chelsa_snow_inputs.csv"

variables = [
    "pr", "tas", "tasmin", "tasmax",
    "hurs", "sfcWind", "ps",
]

locations = {
    1984: {
        "Stampede Pass": (47.2767, -121.3372),
        "Flagstaff Airport": (35.14427, -111.66637),
    },
    1990: {
        "Revelstoke Airport Rd": (50.9533, -118.1664),
    },
}

observed = {
    "Stampede Pass": 114.76,
    "Flagstaff Airport": 28.74,
    "Revelstoke Airport Rd": 89.45,
}

month = 12
start = time.perf_counter()

# =========================================================
# PART 1: Retrieve and cache CHELSA inputs
# =========================================================

fields = ["date", "location"] + variables
cache = {}

if cache_path.exists():
    with cache_path.open(newline="") as f:
        for row in csv.DictReader(f):
            key = (row["date"], row["location"])
            cache[key] = row

    print(f"Loaded {len(cache)} cached records")


def save_cache():
    temp_path = cache_path.with_suffix(".tmp")

    with temp_path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(cache.values())

    temp_path.replace(cache_path)


with rasterio.Env(
    GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
    CPL_VSIL_CURL_USE_HEAD="NO",
    GDAL_HTTP_TIMEOUT="30",
    GDAL_HTTP_MAX_RETRY="2",
):
    for year, stations in locations.items():

        days = calendar.monthrange(year, month)[1]

        for day in range(1, days + 1):

            date = f"{year}-{month:02d}-{day:02d}"

            for name in stations:
                key = (date, name)

                if key not in cache:
                    cache[key] = {
                        "date": date,
                        "location": name,
                        **{var: "" for var in variables},
                    }

            missing = [
                var for var in variables
                if any(
                    cache[(date, name)][var] == ""
                    for name in stations
                )
            ]

            if not missing:
                continue

            print(f"Fetching {date}", flush=True)

            for var in missing:

                bucket = f"chelsadaily{var.lower()}"

                filename = (
                    f"CHELSA_{var}_{day:02d}_{month:02d}_"
                    f"{year}_V.2.1.tif"
                )

                url = (
                    f"{base_url}/{bucket}/"
                    f"chelsa/global/daily/{var}/"
                    f"{year}/{filename}"
                )

                try:
                    with rasterio.open(
                        f"/vsicurl/{url}"
                    ) as src:

                        for name, (lat, lon) in stations.items():

                            row = cache[(date, name)]

                            if row[var] != "":
                                continue

                            raw = next(
                                src.sample(
                                    [(lon, lat)],
                                    masked=True
                                )
                            )[0]

                            if np.ma.is_masked(raw):
                                print(f"  {name}: {var} missing")
                                continue

                            value = (
                                float(raw) * src.scales[0]
                                + src.offsets[0]
                            )

                            if math.isfinite(value):
                                row[var] = value

                except rasterio.errors.RasterioIOError as exc:
                    print(f"  Failed: {var}")
                    print(exc)

            # Save after each day so we can restart.
            save_cache()

print(f"\nCache records: {len(cache)}")
print(f"Cache file: {cache_path}")


# =========================================================
# PART 2: Snowfall estimation
# =========================================================

def saturation_pressure(t, ice=False):
    """Approximate saturation vapor pressure in hPa."""

    if ice:
        return 6.112 * math.exp(
            22.46 * t / (272.62 + t)
        )

    return 6.112 * math.exp(
        17.62 * t / (243.12 + t)
    )


def wet_bulb(t, rh, pressure):
    """
    Approximate liquid-water wet-bulb temperature in C.
    RH is a fraction, pressure is hPa.
    """

    # CHELSA specifies humidity relative to ice below 0 C.
    vapor = rh * saturation_pressure(t, ice=(t < 0))

    gamma = 0.00066 * pressure

    low = t - 50.0
    high = t

    # Solve the psychrometric equation by bisection.
    for _ in range(40):
        mid = (low + high) / 2.0

        estimate = (
            saturation_pressure(mid)
            - gamma * (t - mid)
        )

        if estimate > vapor:
            high = mid
        else:
            low = mid

    return (low + high) / 2.0


def snowfall_fraction(tw):
    """Experimental transition between snow and rain."""

    return max(0.0, min(1.0, (1.0 - tw) / 2.0))


def snow_ratio(temp, wind):
    """Our previous experimental fresh-snow density model."""

    density = (
        109.0 + 6.0 * temp
        + 26.0 * math.sqrt(wind)
    )

    density = max(50.0, min(450.0, density))

    return 1000.0 / density


for year, stations in locations.items():

    days = calendar.monthrange(year, month)[1]

    for name in stations:

        print(f"\n{name} - {year}-{month:02d}")

        total_prcp = 0.0
        total_rain = 0.0
        total_swe = 0.0
        total_snow = 0.0

        valid = 0
        mixed_days = 0
        ratios = []

        for day in range(1, days + 1):

            date = f"{year}-{month:02d}-{day:02d}"
            row = cache[(date, name)]

            if any(row[var] == "" for var in variables):
                print(f"  {date}: Incomplete inputs")
                continue

            pr = float(row["pr"])
            temp = float(row["tas"]) - 273.15
            tmin = float(row["tasmin"]) - 273.15
            tmax = float(row["tasmax"]) - 273.15
            rh = float(row["hurs"])
            wind = float(row["sfcWind"])
            pressure = float(row["ps"])

            if not (
                pr >= 0
                and 0 <= rh <= 1
                and wind >= 0
                and pressure > 0
                and tmin <= tmax
            ):
                print(f"  {date}: Invalid inputs")
                continue

            valid += 1

            tw = wet_bulb(temp, rh, pressure)
            fraction = snowfall_fraction(tw)
            ratio = snow_ratio(temp, wind)

            swe = pr * fraction
            rain = pr - swe
            snow = swe * ratio

            total_prcp += pr
            total_rain += rain
            total_swe += swe
            total_snow += snow

            if pr > 0 and 0 < fraction < 1:
                mixed_days += 1

            if swe > 0:
                ratios.append(ratio)

        print(f"Valid days: {valid}/{days}")
        print(f"Estimated mixed-phase days: {mixed_days}")

        if valid == 0:
            print("NoData")
            continue

        print(f"Precipitation: {total_prcp / 25.4:.2f} in")
        print(f"Estimated rain: {total_rain / 25.4:.2f} in")
        print(f"Estimated SWE: {total_swe / 25.4:.2f} in")

        obs = observed[name]

        print(f"\nObserved snowfall: {obs:.2f} in")

        estimates = {
            "7:1 ratio": total_swe * 7 / 25.4,
            "10:1 ratio": total_swe * 10 / 25.4,
            "15:1 ratio": total_swe * 15 / 25.4,
            "Variable ratio": total_snow / 25.4,
        }

        for method, estimate in estimates.items():
            if valid == days:
                error = 100 * (estimate - obs) / obs
                print(
                    f"  {method}: "
                    f"{estimate:.2f} in ({error:+.1f}%)"
                )
            else:
                print(
                    f"  {method}: "
                    f"{estimate:.2f} in (incomplete)"
                )

        if total_swe > 0:
            print(
                f"\nEffective SLR: "
                f"{total_snow / total_swe:.2f}:1"
            )

            if valid == days:
                print(
                    f"Required SLR: "
                    f"{obs * 25.4 / total_swe:.2f}:1"
                )

        if ratios:
            print(f"Minimum SLR: {min(ratios):.2f}:1")
            print(f"Maximum SLR: {max(ratios):.2f}:1")

print(f"\nTotal elapsed: {time.perf_counter() - start:.1f} sec")