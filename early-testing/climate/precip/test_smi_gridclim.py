
import requests
import fsspec
import xarray as xr

BASE = (
    "https://opendata-download-metanalys"
    ".smhi.se/gridclim"
)

VARIABLES = ["snd", "pr", "tas"]

PERIOD = "19950101-19950131"

for variable in VARIABLES:
    filename = (
        f"{variable}_NORDIC-3_SMHI-UERRA-Harmonie"
        f"_RegRean_v1_Gridpp_v1.0.1_day_{PERIOD}.nc"
    )

    url = f"{BASE}/{variable}/{filename}"

    print(f"\n{'=' * 60}")
    print(variable)

    with requests.get(
        url,
        headers={"Range": "bytes=0-7"},
        stream=True,
        timeout=30,
    ) as response:

        response.raise_for_status()

        print("HTTP status:", response.status_code)
        print("Content-Range:", response.headers.get("Content-Range"))
        print("Header:", response.raw.read(8))

        if response.status_code != 206:
            print("Range requests unavailable")
            continue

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

            for name in ds.data_vars:
                data = ds[name]

                print(f"\n  {name}")
                print("    Shape:", data.shape)
                print("    Dimensions:", data.dims)
                print("    Attributes:", data.attrs)
                print("    Chunks:", data.encoding.get("chunksizes"))
                print("    Fill value:", data.encoding.get("_FillValue"))

            print("\nCoordinates:")

            for name in ds.coords:
                coord = ds[name]

                print(f"  {name}: {coord.shape}")
                print(f"    Attributes: {coord.attrs}")

                if coord.ndim == 1 and coord.size:
                    print(f"    First: {coord[0].values}")
                    print(f"    Last:  {coord[-1].values}")
