import requests
import gzip
import xarray as xr
from pathlib import Path
import numpy as np

filename = "gpcc_precipitation_analysis_climatology_1981_2010_v2025_025.nc"

url = (
    "https://opendata.dwd.de/climate_environment/GPCC/"
    "GPCC_Precipitation_Analysis_Climatology/Version_2025/"
    + filename + ".gz"
)

path = Path(filename)

if not path.exists():
    print("Downloading GPCC climatology...", flush=True)

    response = requests.get(url, timeout=180)
    response.raise_for_status()

    path.write_bytes(gzip.decompress(response.content))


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

metrics = {
    "gpcc_num_gauge": "Gauges in cell",
    "gpcc_num_gauge_by_interpolation": "Contributing gauges",
    "gpcc_mean_distance_of_gauges_by_interpolation":
        "Gauge distance (km)",
    "gpcc_interpolation_error": "Interpolation error (mm)",
}

with xr.open_dataset(path, decode_times=False) as ds:
    for name, (lat, lon) in locations.items():
        print(f"\n{name}")

        point = ds.sel(lat=lat, lon=lon, method="nearest")

        print(f"Grid center: {point.lat.item()}, "
              f"{point.lon.item()}")

        values = point["gpcc_precip"].values

        valid = values[np.isfinite(values)]

        print(f"Valid months: {len(valid)}/12")

        if len(valid) == 12:
            print(f"Annual precipitation: "
                  f"{valid.sum() / 25.4:.2f} in/year")
        else:
            print("Incomplete precipitation data")

        for var, label in metrics.items():
            values = point[var].values
            valid = values[np.isfinite(values)]

            if len(valid):
                print(f"{label}: "
                      f"mean={valid.mean():.2f}, "
                      f"min={valid.min():.2f}, "
                      f"max={valid.max():.2f}")
            else:
                print(f"{label}: NoData")