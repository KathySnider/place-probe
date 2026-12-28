import requests
import zipfile
import io

from pathlib import Path
from rasterio.io import ZipMemoryFile

base = (
    "https://ftp.prism.oregonstate.edu/"
    "archive/normals/us/1981-2010/800m/"
)

locations = {
    "Snoqualmie Falls": (47.5414, -121.8361),
    "Stampede Pass":   (47.2767, -121.3372),
    "Cle Elum":        (47.1889, -120.9131),
    "Ellensburg":     (46.9692, -120.5400),
}

variables = [
    ("ppt", "14", "Annual precipitation"),
]

for var, month, label in variables:
    filename = (
        f"PRISM_{var}_30yr_normal_"
        f"1981_2010_800m_{month}_bil.zip"
    )

    path = Path(filename)

    if not path.exists():
        url = f"{base}{var}/monthly/{filename}"
        print(f"Downloading {filename}...")
        response = requests.get(url, timeout=120)
        response.raise_for_status()
        path.write_bytes(response.content)

    data = path.read_bytes()

    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        bil = next(
            name for name in archive.namelist()
            if name.endswith(".bil")
        )

    print(f"\n{label}")

    with ZipMemoryFile(data) as z:
        with z.open(bil) as src:
            for name, (lat, lon) in locations.items():
                value = next(
                    src.sample([(lon, lat)], masked=True)
                )[0]

                if value is not None and not bool(
                    getattr(value, "mask", False)
                ):
                    inches = float(value) / 25.4
                    print(f"{name}: {inches:.2f} in/year")
                else:
                    print(f"{name}: NoData")