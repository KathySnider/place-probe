import argparse
import numpy as np

from datetime import date, timedelta
from netCDF4 import Dataset, num2date
from pyproj import Transformer

import json
import sys
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from common.paths import SENORGE_CACHE

URL = (
    "https://thredds.met.no/thredds/dodsC/"
    "senorge/seNorge_2018/Archive/"
    "seNorge2018_2020.nc"
)

parser = argparse.ArgumentParser()
parser.add_argument(
    "--days", type=int, choices=range(1, 367), default=1
)
args = parser.parse_args()

LAT = 69.65370
LON = 18.93680

transformer = Transformer.from_crs(
    "EPSG:4326", "EPSG:32633", always_xy=True
)

x, y = transformer.transform(LON, LAT)

with Dataset(URL) as ds:

    xs = np.asarray(ds.variables["X"][:])
    ys = np.asarray(ds.variables["Y"][:])

    ix = int(np.argmin(np.abs(xs - x)))
    iy = int(np.argmin(np.abs(ys - y)))

    distance = np.hypot(xs[ix] - x, ys[iy] - y)

    print(f"Station UTM: {x:.2f}, {y:.2f}")
    print(f"Grid UTM: {xs[ix]}, {ys[iy]}")
    print(f"Cell: ({iy}, {ix})")
    print(f"Distance: {distance:.1f} m")

    time = ds.variables["time"]
    bounds = ds.variables["time_bnds"]

    times = num2date(
        time[:args.days],
        units=time.units,
        calendar=time.calendar,
    )

    intervals = num2date(
        bounds[:args.days, :],
        units=getattr(bounds, "units", time.units),
        calendar=time.calendar,
    )

    for i, (start, end) in enumerate(intervals):

        day = date(2020, 1, 1) + timedelta(days=i)

        expected = [
            f"{day - timedelta(days=1)} 06:00:00",
            f"{day} 06:00:00",
        ]

        actual = [str(start), str(end)]

        if actual != expected:
            raise ValueError(
                f"Unexpected bounds for {day}: {actual}"
            )

    print(f"First timestamp: {times[0]}")
    print(f"First interval: {intervals[0]}")
    print(f"Last timestamp: {times[-1]}")

    # Fetch only one grid cell.
    rr = ds.variables["rr"]

    if rr.units != "kg/m^2":
        raise ValueError(f"Unexpected units: {rr.units}")

    values = np.ma.asarray(rr[:args.days, iy, ix])

    valid = values.compressed()
    valid = valid[np.isfinite(valid) & (valid >= 0)]

    print(f"\nValid days: {len(valid)}/{args.days}")
    print(f"Precipitation total: {valid.sum():.2f} mm")
    

    if args.days == 1:
        print(f"Daily value: {values[0]}")

    if args.days == 366:

        SENORGE_CACHE.mkdir(parents=True, exist_ok=True)

        data = {}

        for i, value in enumerate(values):

            day = date(2020, 1, 1) + timedelta(days=i)

            if np.ma.is_masked(value):
                data[str(day)] = None

            else:
                v = float(value)
                data[str(day)] = (
                    v if np.isfinite(v) and v >= 0 else None
                )

        payload = {
            "source": URL,
            "dataset_version": ds.version,
            "precipitation_version": rr.version,
            "variable": "rr",
            "units": "mm",
            "cell": [iy, ix],
            "grid_x": float(xs[ix]),
            "grid_y": float(ys[iy]),
            "distance_m": float(distance),
            "values": data,
        }

        path = SENORGE_CACHE / (
            "SN90450_2020_senorge2018_rr_23.11.json"
        )

        tmp = path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(payload, indent=2),
            encoding="utf-8"
        )
        tmp.replace(path)

        print(f"Cache: {path}")