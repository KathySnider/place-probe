import rasterio

base = (
    "https://os.zhdk.cloud.switch.ch/chelsav2/"
    "GLOBAL/climatologies/1981-2010/"
)

locations = {
    "Dunstaffnage": (56.451, -5.439),
    "Braemar":     (57.011, -3.396),
    "Nairn":       (57.593, -3.821),
}

variables = [
    ("tasmin", "01", "January average low"),
    ("tasmax", "07", "July average high"),
]

with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"):
    for var, month, label in variables:
        url = (
            f"{base}{var}/"
            f"CHELSA_{var}_{month}_1981-2010_V.2.1.tif"
        )

        print(f"\n{label}")

        with rasterio.open(url) as src:
            print("CRS:", src.crs)
            print("Resolution:", src.res)
            print("Scale:", src.scales)
            print("Offset:", src.offsets)
            print("Units:", src.units)
            print("NoData:", src.nodata)

            for name, (lat, lon) in locations.items():
                value = next(
                    src.sample([(lon, lat)], masked=True)
                )[0]

                celsius = float(value) * src.scales[0] + src.offsets[0]
                fahrenheit = celsius * 9 / 5 + 32
                print(f"{name}: {fahrenheit:.1f} F")