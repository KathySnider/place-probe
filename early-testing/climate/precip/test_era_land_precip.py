import os
import xarray as xr
import numpy as np
import time


key = os.environ["CDSAPI_KEY"]

url = (
    "https://arco.datastores.ecmwf.int/"
    "cadl-arco-geo-009/arco/reanalysis_era5_land/"
    "sfc-pressure-precipitation/geoChunked.zarr"
)

ds = xr.open_zarr(
    url,
    consolidated=True,
    storage_options={
        "headers": {
            "Authorization": f"Bearer {key}"
        }
    }
)

locations = {
    "Death Valley NP": (36.46263, -116.8672),
    "Sedom":           (31.0306, -0 + 35.3919),

    # Iceland
    "Reykjavik":       (64.1289, -21.9082),
    "Akureyri":        (65.6856, -18.1003),
    "Vestmannaeyjar":  (63.3997, -20.2883),

    # Greenland
    "Nuuk":            (64.1833, -51.7308),
    "Kangerlussuaq":   (67.0133, -50.7172),
    "Tasiilaq":        (65.6111, -37.6367),

    # Alaska
    "Sitka Airport":   (57.0481, -135.3647),
}

expected_hours = 10957 * 24

for name, (lat, lon) in locations.items():
    print(f"\n{name}", flush=True)
    start = time.perf_counter()

    point = ds["tp"].sel(
        latitude=lat,
        longitude=lon,
        method="nearest"
    )

    point = point.sel(
        time=slice(
            "1981-01-01T01:00:00",
            "2011-01-01T00:00:00"
        )
    )

    print(f"Grid center: {point.latitude.item()}, "
          f"{point.longitude.item()}")

    values = point.values

    valid = values[
        np.isfinite(values) &
        (values != np.finfo(np.float32).max)
    ]

    print(f"Valid hours: {len(valid)}/{expected_hours}")

    if len(valid) == expected_hours:
        annual_inches = (
            np.sum(valid, dtype=np.float64)
            * 1000 / 25.4 / 30
        )

        print(f"Annual precipitation: {annual_inches:.2f} in/year")
        print(f"Negative values: {np.count_nonzero(valid < 0)}")
        print(f"Minimum hourly value: {valid.min()} m")
    else:
        print("Incomplete data")

    print(f"Elapsed: {time.perf_counter() - start:.2f} sec")