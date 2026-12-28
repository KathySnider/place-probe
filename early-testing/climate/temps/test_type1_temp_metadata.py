from netCDF4 import Dataset

base = (
    "https://thredds.met.no/thredds/dodsC/ngcd/"
    "version_26.09/TG/type1/2020/01/"
)

for stamp in ["20200101", "20200102"]:
    url = base + f"NGCD_TG_type1_version_26.09_{stamp}.nc"

    with Dataset(url) as ds:
        t = ds.variables["time"]
        b = ds.variables["time_bounds"]

        print(f"\nFile date: {stamp}")
        print("Time attributes:", t.__dict__)
        print("Raw time:", t[:])
        print("Bounds attributes:", b.__dict__)
        print("Raw bounds:", b[:])
        print("Temperature attributes:", ds.variables["TG"].__dict__)