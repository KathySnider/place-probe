import argparse
import json
import math
from datetime import date, timedelta
from pathlib import Path

import numpy as np
from netCDF4 import Dataset, num2date
from pyproj import Transformer


import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from climate.precip.test_thredds import (
    BASE, VERSION,
    axis, metres_factor, get_crs,
)

from climate.precip.test_thredds_norway import STATIONS as COASTAL
from climate.precip.test_thredds_mountains import STATIONS as MOUNTAIN

STATIONS = {**COASTAL, **MOUNTAIN}

YEAR = 2020
from common.paths import NGCD_CACHE

CACHE = (
    NGCD_CACHE / VERSION / "TG" / "norway_type1"
)

CACHE.mkdir(parents=True, exist_ok=True)


def sample(d):
    path = CACHE / f"type1_{d:%Y%m%d}.json"

    url = (
        f"{BASE}/version_{VERSION}/TG/type1/{d:%Y/%m}/"
        f"NGCD_TG_type1_version_{VERSION}_{d:%Y%m%d}.nc"
    )

    expected = [
        f"{d - timedelta(days=1)} 06:00:00",
        f"{d} 06:00:00",
    ]

    if path.exists():
        record = json.loads(path.read_text(encoding="utf-8"))

        if (
            record["url"] == url
            and record["bounds"] == expected
            and record["stations"] ==
                {k: list(v) for k, v in STATIONS.items()}
        ):
            return record["values"], True

    with Dataset(url) as ds:
        var = ds.variables["TG"]

        if var.units != "K":
            raise ValueError(f"Unexpected units: {var.units}")

        t = ds.variables["time"]
        b = ds.variables[t.bounds]

        original_time_units = t.units
        bounds_units = getattr(b, "units", t.units)

        # Workaround for NGCD 26.09 Type 1 TG metadata defect.
        if (
            not hasattr(b, "units")
            and t.units == f"days since {d} 00:00:00"
            and t.size == 1
            and float(t[0]) == 0
        ):
            bounds_units = "days since 1900-01-01 00:00:00"

        raw_bounds = np.asarray(b[:]).ravel()

        bounds = list(map(str, num2date(
            raw_bounds,
            bounds_units,
            getattr(t, "calendar", "standard"),
        )))


        if bounds != expected:
            raise ValueError(f"Incorrect time bounds: {bounds}")

        x = axis(ds, var, "X")
        y = axis(ds, var, "Y")

        xs = np.asarray(x[:], dtype=float) * metres_factor(x)
        ys = np.asarray(y[:], dtype=float) * metres_factor(y)

        crs, _ = get_crs(ds, var)

        tx = Transformer.from_crs(
            "EPSG:4326", crs, always_xy=True
        )

        values = {}

        for name, (lat, lon) in STATIONS.items():
            xp, yp = tx.transform(lon, lat)

            xp *= crs.axis_info[0].unit_conversion_factor
            yp *= crs.axis_info[1].unit_conversion_factor

            if not (
                xs.min() <= xp <= xs.max()
                and ys.min() <= yp <= ys.max()
            ):
                raise ValueError(f"{name} outside grid")

            ix = int(np.argmin(abs(xs - xp)))
            iy = int(np.argmin(abs(ys - yp)))

            index = tuple(
                ix if n == x.name else
                iy if n == y.name else
                0 if n == t.name else slice(None)
                for n in var.dimensions
            )

            raw = np.ma.asarray(var[index]).reshape(-1)[0]

            if np.ma.is_masked(raw):
                value = None
            else:
                kelvin = float(raw)
                value = (
                    kelvin - 273.15
                    if math.isfinite(kelvin) and kelvin > 0
                    else None
                )

            values[name] = value

    record = {
        "url": url,
        "stations": STATIONS,
        "bounds": bounds,
        "units": "degC",
        "values": values,
        "original_time_units": original_time_units,
        "bounds_units_used": bounds_units,
        "raw_bounds": raw_bounds.tolist(),
    }

    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(record, indent=2), encoding="utf-8")
    tmp.replace(path)

    return values, False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--days", type=int, choices=range(1, 367), default=31
    )
    args = parser.parse_args()

    counts = {name: 0 for name in STATIONS}

    for i in range(args.days):
        day = date(YEAR, 1, 1) + timedelta(days=i)
        d = day 

        try:
            values, cached = sample(d)

            print(f"{day} | {'Cached' if cached else 'Fetched'}")

            for name, value in values.items():
                if value is not None:
                    counts[name] += 1
                    print(f"  {name}: {value:.2f} C")
                else:
                    print(f"  {name}: missing")

        except Exception as exc:
            print(f"ERROR {d}: {exc}")

    print("\nCompleteness:")
    for name, count in counts.items():
        print(f"  {name}: {count}/{args.days}")

    print(f"Cache: {CACHE}")


if __name__ == "__main__":
    main()