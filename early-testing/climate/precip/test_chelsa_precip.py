import rasterio

url = (
    "https://os.zhdk.cloud.switch.ch/chelsav2/"
    "GLOBAL/climatologies/1981-2010/bio/"
    "CHELSA_bio12_1981-2010_V.2.1.tif"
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

with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"):
    with rasterio.open(url) as src:
        print("Scale:", src.scales)
        print("Offset:", src.offsets)
        print("Units:", src.units)

        for name, (lat, lon) in locations.items():
            raw = next(
                src.sample([(lon, lat)], masked=True)
            )[0]

            mm = float(raw) * src.scales[0] + src.offsets[0]
            inches = mm / 25.4

            print(f"{name}: {inches:.2f} in/year")