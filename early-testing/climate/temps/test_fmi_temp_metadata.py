import fsspec
import xarray as xr

url = (
    "https://fmi-gridded-obs-daily-1km"
    ".s3.eu-west-1.amazonaws.com/Netcdf/Tday/tday_1995.nc"
)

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
        print("Variables:", list(ds.variables))
        print("Global attributes:", ds.attrs)

        name = next(
            n for n in ds.data_vars if n.lower() == "tday"
        )

        print("Temperature attributes:", ds[name].attrs)
        print("Time attributes:", ds.time.attrs)
        print("First three times:", ds.time.values[:3])

        bounds = ds.time.attrs.get("bounds")

        if bounds and bounds in ds.variables:
            print("Time bounds:", ds[bounds].values[:3])