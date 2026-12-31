from netCDF4 import Dataset

URL = (
    "https://thredds.met.no/thredds/dodsC/"
    "senorge/seNorge_2018/Archive/"
    "seNorge2018_2020.nc"
)

with Dataset(URL) as ds:

    print("Dataset:")
    print(ds)

    print("\nVariable metadata:")

    for name, var in ds.variables.items():

        if (
            var.ndim <= 1
            or name.lower() in (
                "rr", "rra", "time_bounds"
            )
        ):
            print(f"\n{name}:")
            print(var)