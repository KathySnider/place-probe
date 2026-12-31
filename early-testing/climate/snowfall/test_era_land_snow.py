import os
import xarray as xr
import numpy as np
import time
import calendar
import statistics
from collections import defaultdict


key = os.environ["CDSAPI_KEY"]

url = (
    "https://arco.datastores.ecmwf.int/"
    "cadl-arco-geo-030/arco/reanalysis_era5_land/"
    "sfc-snow/geoChunked.zarr"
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

comparison_years = {
    "Stampede Pass": [1981, 1984, 1987],
    "Flagstaff Airport": [
        1982, 1983, 1984, 1985, 1987,
        1988, 1989, 1990, 1991, 1992,
        1993, 1995, 2005, 2006, 2007,
        2008, 2009, 2010
    ],
}

observed = {
    "Stampede Pass": 428.56,
    "Flagstaff Airport": 108.78,
}

locations = {
#    "Dunstaffnage":     (56.4510, -5.4390),
    "Braemar":          (57.0110, -3.3960),
#    "Nairn":            (57.5930, -3.8210),

#    "Snoqualmie Falls": (47.5414, -121.8361),
    "Stampede Pass":    (47.2767, -121.3372),
#    "Cle Elum":         (47.1889, -120.9131),

    "Flagstaff Airport": (35.14427, -111.66637),

#    "McKinley Park":    (63.7195, -148.9656),
#    "Paxson":           (63.0322, -145.4983),
#    "Sitka Airport":    (57.0481, -135.3647),
}

expected_hours = 10957 * 24

for name, (lat, lon) in locations.items():
    print(f"\n{name}", flush=True)
    start = time.perf_counter()

    point = ds["sf"].sel(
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

    print("First timestamp:", point.time.values[0])
    print("Last timestamp:", point.time.values[-1])
        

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

    if name not in comparison_years:
        continue

    totals = []

    for year in comparison_years[name]:
        vals = point.sel(time=str(year)).values

        expected = (365 + calendar.isleap(year)) * 24
        valid = vals[np.isfinite(vals)]

        if len(valid) != expected:
            print(f"{year}: incomplete data")
            continue

        if np.any(valid < -1e-7):
            print(f"{year}: unexpected negative values")
            continue

        water_inches = np.maximum(valid, 0).sum() / 0.0254
        totals.append(water_inches)

        print(f"{year}: {water_inches:.2f} inches SWE")

    if len(totals) == len(comparison_years[name]):
        avg = statistics.mean(totals)

        print(f"Matched annual SWE: {avg:.2f} inches")

        for ratio in [7, 10, 15]:
            print(f"Snowfall at {ratio}:1: {avg * ratio:.2f} inches")

        if avg > 0:
            print(f"Implied ratio: {observed[name] / avg:.2f}:1")

