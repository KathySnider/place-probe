import time
import numpy as np
import rasterio

base_url = "https://zhc-c.s3.cloud.switch.ch"

variables = [
    "pr",
    "tas",
    "tasmin",
    "tasmax",
    "hurs",
    "sfcWind",
    "ps",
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

month = 12
day = 1

start = time.perf_counter()

with rasterio.Env(
    GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
    CPL_VSIL_CURL_USE_HEAD="NO",
    GDAL_HTTP_TIMEOUT="30",
    GDAL_HTTP_MAX_RETRY="2",
):
    for year, stations in locations.items():

        print(f"\n{year}-{month:02d}-{day:02d}")

        for var in variables:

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

            print(f"\n{var}", flush=True)

            try:
                with rasterio.open(
                    f"/vsicurl/{url}"
                ) as src:

                    scale = src.scales[0]
                    offset = src.offsets[0]

                    print("Resolution:", src.res)
                    print("Data type:", src.dtypes)
                    print("Scale:", scale)
                    print("Offset:", offset)
                    print("Units:", src.units)
                    print("NoData:", src.nodata)

                    for name, (lat, lon) in stations.items():

                        raw = next(
                            src.sample(
                                [(lon, lat)], masked=True
                            )
                        )[0]

                        if np.ma.is_masked(raw):
                            print(f"  {name}: NoData")
                            continue

                        scaled = float(raw) * scale + offset

                        print(
                            f"  {name}: "
                            f"raw={raw}, scaled={scaled:.3f}"
                        )

            except rasterio.errors.RasterioIOError as exc:
                print("Unable to read:", url)
                print(exc)

print(f"\nTotal elapsed: {time.perf_counter() - start:.1f} sec")