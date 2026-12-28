from netCDF4 import Dataset, num2date

url = (
    "https://thredds.met.no/thredds/dodsC/ngcd/"
    "version_26.09/TG/type2/1995/01/"
    "NGCD_TG_type2_version_26.09_19950101.nc"
)

with Dataset(url) as ds:
    print("Variables:", list(ds.variables))

    tg = ds.variables["TG"]
    t = ds.variables["time"]

    print("Dimensions:", tg.dimensions)
    print("Shape:", tg.shape)
    print("Temperature attributes:", tg.__dict__)
    print("Time attributes:", t.__dict__)

    calendar = getattr(t, "calendar", "standard")

    print("Time:", num2date(t[:], t.units, calendar))

    bounds_name = getattr(t, "bounds", "time_bounds")

    if bounds_name in ds.variables:
        b = ds.variables[bounds_name]

        print("Time bounds:", num2date(
            b[:],
            getattr(b, "units", t.units),
            calendar,
        ))