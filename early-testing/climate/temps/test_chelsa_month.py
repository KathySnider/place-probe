import rasterio
import numpy as np
import time
import calendar

base = "https://zhc-c.s3.cloud.switch.ch"

locations = {
    "Dunstaffnage":    (56.451, -5.439),
    "Braemar":        (57.011, -3.396),
    "Nairn":          (57.593, -3.821),
    "Skagway airport": (59.45383, -135.32769),
}

year = 2010
month = 7
days = calendar.monthrange(year, month)[1]

results = {
    name: {"tasmin": [], "tasmax": []}
    for name in locations
}

start = time.perf_counter()

with rasterio.Env(
    GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
    CPL_VSIL_CURL_USE_HEAD="NO",
):
    for day in range(1, days + 1):
        print(f"{year}-{month:02d}-{day:02d}", flush=True)

        for var in ("tasmin", "tasmax"):
            url = (
                f"{base}/chelsadaily{var}/"
                f"chelsa/global/daily/{var}/{year}/"
                f"CHELSA_{var}_{day:02d}_{month:02d}_"
                f"{year}_V.2.1.tif"
            )

            try:
                with rasterio.open(url) as src:
                    for name, (lat, lon) in locations.items():
                        value = next(
                            src.sample(
                                [(lon, lat)], masked=True
                            )
                        )[0]

                        if np.ma.is_masked(value):
                            continue

                        kelvin = (
                            float(value) * src.scales[0]
                            + src.offsets[0]
                        )

                        temp_f = (kelvin - 273.15) * 9 / 5 + 32
                        results[name][var].append(temp_f)

            except rasterio.errors.RasterioIOError as e:
                print(f"Error reading {var}: {e}")

for name, variables in results.items():
    print(f"\n{name}")

    for var, values in variables.items():
        print(f"\n  {var}: {len(values)}/{days} days")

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