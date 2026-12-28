import requests

BASE = (
    "https://fmi-gridded-obs-daily-1km"
    ".s3.eu-west-1.amazonaws.com/Netcdf"
)

for variable in ["Snow", "RRday", "Tday", "Rh"]:
    url = f"{BASE}/{variable}/{variable.lower()}_1995.nc"

    print(f"\n{variable}")

    with requests.get(
        url,
        headers={"Range": "bytes=0-7"},
        stream=True,
        timeout=30,
    ) as response:

        response.raise_for_status()

        header = response.raw.read(8)

        print("HTTP status:", response.status_code)
        print("Content-Range:", response.headers.get("Content-Range"))
        print("Header:", header)

        if header.startswith(b"CDF\x01"):
            print("Format: NetCDF classic")
        elif header.startswith(b"CDF\x02"):
            print("Format: NetCDF 64-bit offset")
        elif header.startswith(b"CDF\x05"):
            print("Format: CDF-5")
        elif header.startswith(b"\x89HDF"):
            print("Format: HDF5 / possible NetCDF-4")
        else:
            print("Format: Unknown")

        print("Range requests supported:", response.status_code == 206)