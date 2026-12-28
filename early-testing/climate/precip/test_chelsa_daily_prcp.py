import calendar
import math
import time

import numpy as np
import rasterio

base_url = (
    "https://zhc-c.s3.cloud.switch.ch/"
    "chelsadailypr/chelsa/global/daily/pr"
)

locations = {
    1984: {
        "Stampede Pass": (47.2767, -121.3372),
        "Flagstaff Airport": (35.14427, -111.66637),
    },
    1990: {
        "Revelstoke Airport Rd": (50.9533, -118.1664),
    },
}

months = [7, 8, 12]

start = time.perf_counter()

with rasterio.Env(
    GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
    CPL_VSIL_CURL_USE_HEAD="NO",
    GDAL_HTTP_TIMEOUT="30",
    GDAL_HTTP_MAX_RETRY="2",
):
    for year, stations in locations.items():
        for month in months:

            days = calendar.monthrange(year, month)[1]

            print(f"\n{calendar.month_name[month]} {year}")

            results = {
                name: [] for name in stations
            }

            metadata_printed = False

            for day in range(1, days + 1):

                filename = (
                    f"CHELSA_pr_{day:02d}_{month:02d}_"
                    f"{year}_V.2.1.tif"
                )

                url = f"{base_url}/{year}/{filename}"

                print(
                    f"\n{year}-{month:02d}-{day:02d}",
                    flush=True
                )

                try:
                    with rasterio.open(
                        f"/vsicurl/{url}"
                    ) as src:

                        scale = src.scales[0]
                        offset = src.offsets[0]

                        if not metadata_printed:
                            print("URL:", url)
                            print("Resolution:", src.res)
                            print("Data type:", src.dtypes)
                            print("Scale:", src.scales)
                            print("Offset:", src.offsets)
                            print("Units:", src.units)
                            print("NoData:", src.nodata)

                            metadata_printed = True

                        for name, (lat, lon) in stations.items():

                            sample = next(
                                src.sample(
                                    [(lon, lat)],
                                    masked=True
                                )
                            )[0]

                            if np.ma.is_masked(sample):
                                print(f"  {name}: NoData")
                                continue

                            mm = float(sample) * scale + offset

                            if not math.isfinite(mm) or mm < 0:
                                print(f"  {name}: Invalid data")
                                continue

                            inches = mm / 25.4

                            results[name].append(inches)

                            print(
                                f"  {name}: {inches:.3f} inches"
                            )

                except rasterio.errors.RasterioIOError as exc:
                    print("Unable to read:", url)
                    print(exc)

                    if not metadata_printed:
                        raise SystemExit(
                            "Cannot open first daily raster."
                        )

            print("\nMonthly summary:")

            for name, values in results.items():

                print(f"\n{name}")
                print(f"Valid days: {len(values)}/{days}")

                if values:
                    print(
                        f"Recorded precipitation: "
                        f"{sum(values):.2f} inches"
                    )
                    print(
                        f"Maximum daily precipitation: "
                        f"{max(values):.2f} inches"
                    )

                    if len(values) != days:
                        print("WARNING: Incomplete month")
                else:
                    print("NoData")

print(f"\nTotal elapsed: {time.perf_counter() - start:.1f} sec")