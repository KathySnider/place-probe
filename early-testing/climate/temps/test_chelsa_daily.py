import rasterio
import time
import numpy as np

base_url = (
    "https://zhc-c.s3.cloud.switch.ch/"
    "chelsadailytasmin/chelsa/global/daily/tasmin"
)

locations = {
    "Dunstaffnage":    (56.451, -5.439),
    "Braemar":        (57.011, -3.396),
    "Nairn":          (57.593, -3.821),
    "Skagway airport": (59.45383, -135.32769),
}

dates = [
    (2010, 1, 1),
    (2010, 7, 1),
]

with rasterio.Env(
    GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
    CPL_VSIL_CURL_USE_HEAD="NO",
):
    for year, month, day in dates:
        url = (
            f"{base_url}/{year}/"
            f"CHELSA_tasmin_{day:02d}_{month:02d}_{year}_V.2.1.tif"
        )

        print(f"\n{year}-{month:02d}-{day:02d}", flush=True)
        start = time.perf_counter()

        with rasterio.open(url) as src:
            print("Dimensions:", src.width, src.height)
            print("Resolution:", src.res)
            print("Data type:", src.dtypes)
            print("Scale:", src.scales)
            print("Offset:", src.offsets)
            print("Units:", src.units)
            print("NoData:", src.nodata)

            for name, (lat, lon) in locations.items():
                value = next(
                    src.sample([(lon, lat)], masked=True)
                )[0]

                if value is np.ma.masked:
                    print(f"{name}: NoData")
                    continue

                scaled = (
                    float(value) * src.scales[0]
                    + src.offsets[0]
                )
                fahrenheit = (scaled - 273.15) * 9 / 5 + 32
                print(f"{name}: {fahrenheit:.1f} F")

        print(f"Elapsed: {time.perf_counter() - start:.2f} sec")