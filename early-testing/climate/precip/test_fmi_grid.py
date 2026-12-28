import time

import fsspec
import numpy as np
import xarray as xr
from pyproj import Transformer

BASE = (
    "https://fmi-gridded-obs-daily-1km"
    ".s3.eu-west-1.amazonaws.com/Netcdf"
)

YEAR = 1995
LAT = 67.36666667
LON = 26.62888889
DAYS = 7

VARIABLES = ["Snow", "RRday", "Tday", "Rh"]

start = time.perf_counter()

transformer = Transformer.from_crs(
    "EPSG:4326",
    "EPSG:3067",
    always_xy=True,
)

x, y = transformer.transform(LON, LAT)

print("Sodankylä - Tähtelä")
print(f"Target: {LAT:.5f}, {LON:.5f}")
print(f"Projected coordinates: {x:.0f}, {y:.0f}")


def find_dimension(dims, candidates):
    for dim in dims:
        if dim.lower() in candidates:
            return dim

    raise ValueError(f"Unexpected dimensions: {dims}")


for variable in VARIABLES:
    started = time.perf_counter()

    url = (
        f"{BASE}/{variable}/"
        f"{variable.lower()}_{YEAR}.nc"
    )

    print(f"\n{'=' * 60}")
    print(variable)

    with fsspec.open(
        url,
        mode="rb",
        block_size=65536,
        cache_type="blockcache",
    ) as remote:

        with xr.open_dataset(
            remote,
            engine="h5netcdf",
            cache=False,
        ) as ds:

            print("Dimensions:", dict(ds.sizes))
            print("Variables:", list(ds.data_vars))

            name = next(
                name for name in ds.data_vars
                if name.lower() == variable.lower()
            )

            data = ds[name]

            print("Shape:", data.shape)
            print("Dimension order:", data.dims)
            print("Data type:", data.dtype)
            print("Units:", data.attrs.get("units"))
            print("Chunks:", data.encoding.get("chunksizes"))
            print("Fill value:", data.encoding.get("_FillValue"))

            # Support both old and new FMI metadata.
            xdim = find_dimension(
                data.dims, {"lon", "easting", "x"}
            )
            ydim = find_dimension(
                data.dims, {"lat", "northing", "y"}
            )
            tdim = find_dimension(
                data.dims, {"time"}
            )

            xs = ds[xdim].values
            ys = ds[ydim].values

            if not (
                np.min(xs) <= x <= np.max(xs)
                and np.min(ys) <= y <= np.max(ys)
            ):
                raise ValueError("Target outside grid")

            xi = int(np.argmin(np.abs(xs - x)))
            yi = int(np.argmin(np.abs(ys - y)))

            print(f"Grid center: {xs[xi]:.0f}, {ys[yi]:.0f}")
            print(f"Grid indices: x={xi}, y={yi}")
            print(
                f"Distance: "
                f"{np.hypot(xs[xi] - x, ys[yi] - y):.1f} m"
            )

            # Load only one grid cell for seven days.
            point = data.isel({
                xdim: xi,
                ydim: yi,
                tdim: slice(0, DAYS),
            }).load()

            print("\nDaily values:")

            values = point.values

            for date, value in zip(
                point[tdim].values, values
            ):
                print(f"  {date}: {float(value):.3f}")

            print(
                f"Valid days: "
                f"{np.isfinite(values).sum()}/{DAYS}"
            )

    print(f"Elapsed: {time.perf_counter() - started:.2f} sec")

print(f"\nTotal elapsed: {time.perf_counter() - start:.2f} sec")