
import calendar
import json
import math
import time
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

import fsspec
import numpy as np
import requests
import xarray as xr
from pyproj import Transformer


BASE = (
    "https://fmi-gridded-obs-daily-1km"
    ".s3.eu-west-1.amazonaws.com/Netcdf"
)

WFS = "https://opendata.fmi.fi/wfs"

STATIONS = {
    "Sodankyla - Tahtela": 101932,
#    "Rovaniemi Airport": 101920,
    "Helsinki - Kaisaniemi": 100971,
    "Rovaniemi - Apukka": 101933,
}

YEARS = [1995, 2005, 2010]

VARIABLES = {
    "Snow": "snow",
    "RRday": "rrday",
    "Tday": "tday",
}

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from common.paths import FMI_CACHE

CACHE = FMI_CACHE
CACHE.mkdir(exist_ok=True)

TRANSFORMER = Transformer.from_crs(
    "EPSG:4326",
    "EPSG:3067",
    always_xy=True,
)

SESSION = requests.Session()


def days_in_year(year):
    count = 366 if calendar.isleap(year) else 365

    return [
        (date(year, 1, 1) + timedelta(days=i)).isoformat()
        for i in range(count)
    ]


def save_json(path, data):
    temporary = path.with_suffix(".tmp")

    temporary.write_text(
        json.dumps(data, allow_nan=False),
        encoding="utf-8",
    )

    temporary.replace(path)


def get_observations(station, year):
    path = CACHE / f"obs_{station}_{year}.xml"

    if path.exists():
        print("  Observations: cached")
        root = ET.fromstring(path.read_bytes())

    else:
        print("  Fetching observations...", flush=True)

        params = {
            "service": "WFS",
            "version": "2.0.0",
            "request": "getFeature",
            "storedquery_id":
                "fmi::observations::weather::daily::simple",
            "fmisid": station,
            "starttime": f"{year}-01-01T00:00:00Z",
            "endtime": f"{year}-12-31T23:59:59Z",
            "parameters": "snow,rrday,tday",
        }

        response = SESSION.get(
            WFS,
            params=params,
            timeout=120,
        )

        if not response.ok:
            print(response.text[:1000])

        response.raise_for_status()

        root = ET.fromstring(response.content)

        if root.tag.endswith("ExceptionReport"):
            raise ValueError(response.text[:1000])

        path.write_bytes(response.content)

    values = defaultdict(lambda: defaultdict(set))
    negative_codes = Counter()
    dry_days = 0
    trace_days = 0
    positions = set()

    valid_dates = set(days_in_year(year))

    for element in root.findall(".//{*}BsWfsElement"):
        stamp = element.findtext(".//{*}Time")
        name = element.findtext(".//{*}ParameterName")
        value = element.findtext(".//{*}ParameterValue")
        position = element.findtext(".//{*}pos")

        if position:
            coords = position.split()

            if len(coords) >= 2:
                lat, lon = map(float, coords[:2])

                positions.add((
                    round(lat, 5),
                    round(lon, 5),
                ))

        if not stamp or not name or value is None:
            continue

        name = name.lower()
        day = stamp[:10]

        if name not in VARIABLES.values():
            continue

        if day not in valid_dates:
            continue

        try:
            value = float(value)
        except ValueError:
            continue

        if not math.isfinite(value):
            continue

        # FMI precipitation conventions:
        # -1 = no precipitation; 0 = trace.
        if name == "rrday":
            if value == -1:
                dry_days += 1
                value = 0.0
            elif value == 0:
                trace_days += 1

        # FMI snow depth conventions:
        # -1 = no snow; 0 = snow only in surrounding areas.
        elif name == "snow":
            if value == -1:
                value = 0.0

        # Do not silently interpret undocumented negatives.
        if name in ("snow", "rrday") and value < 0:
            negative_codes[(name, value)] += 1
            continue

        values[name][day].add(value)

    if len(positions) != 1:
        raise ValueError(
            f"Expected one station position, found {positions}"
        )

    coordinates = next(iter(positions))

    observations = {}
    conflicts = Counter()

    for name in VARIABLES.values():
        observations[name] = {}

        for day, candidates in values[name].items():
            if len(candidates) == 1:
                observations[name][day] = next(iter(candidates))
            else:
                conflicts[name] += 1

    print(f"  Station coordinates: {coordinates}")
    print(f"  Dry precipitation records: {dry_days}")
    print(f"  Trace precipitation records: {trace_days}")
    print(f"  Other negative codes: {dict(negative_codes)}")
    print(f"  Conflicting dates excluded: {dict(conflicts)}")

    return observations, coordinates


def find_dimension(dims, candidates):
    for dim in dims:
        if dim.lower() in candidates:
            return dim

    raise ValueError(f"Unexpected dimensions: {dims}")


def get_grid(station, year, variable, lat, lon):
    path = CACHE / (
        f"grid_{station}_{year}_{variable}_{lat}_{lon}.json"
    )

    if path.exists():
        print(f"  {variable}: cached")
        return json.loads(path.read_text())["values"]

    started = time.perf_counter()

    url = (
        f"{BASE}/{variable}/"
        f"{variable.lower()}_{year}.nc"
    )

    x, y = TRANSFORMER.transform(lon, lat)

    print(f"  Fetching {variable}...", flush=True)

    with fsspec.open(
        url,
        mode="rb",
        block_size=65536,
        cache_type="blockcache",
    ) as remote:

        with xr.open_dataset(
            remote,
            engine="h5netcdf",
            cache=False,
        ) as ds:

            name = next(
                n for n in ds.data_vars
                if n.lower() == variable.lower()
            )

            data = ds[name]

            xdim = find_dimension(
                data.dims, {"lon", "easting", "x"}
            )

            ydim = find_dimension(
                data.dims, {"lat", "northing", "y"}
            )

            tdim = find_dimension(data.dims, {"time"})

            xs = ds[xdim].values
            ys = ds[ydim].values

            if not (
                np.min(xs) <= x <= np.max(xs)
                and np.min(ys) <= y <= np.max(ys)
            ):
                raise ValueError("Station outside grid")

            xi = int(np.argmin(np.abs(xs - x)))
            yi = int(np.argmin(np.abs(ys - y)))

            distance = float(
                np.hypot(xs[xi] - x, ys[yi] - y)
            )

            print(
                f"    Grid distance: {distance:.1f} m"
                f" | Units: {data.attrs.get('units')}",
                flush=True,
            )

            point = data.isel({
                xdim: xi,
                ydim: yi,
            }).load()

            result = {}

            for stamp, value in zip(
                point[tdim].values,
                point.values,
            ):
                day = str(stamp)[:10]
                value = float(value)

                if not day.startswith(str(year)):
                    continue

                if day in result:
                    raise ValueError(f"Duplicate grid date: {day}")

                if not math.isfinite(value):
                    result[day] = None
                elif variable != "Tday" and value < 0:
                    result[day] = None
                else:
                    result[day] = value

    save_json(path, {
        "url": url,
        "latitude": lat,
        "longitude": lon,
        "grid_distance_m": distance,
        "values": result,
    })

    count = sum(v is not None for v in result.values())

    print(
        f"    Valid days: {count}"
        f" | Elapsed: {time.perf_counter() - started:.2f} sec"
    )

    return result


def longest_cover(dates, values):
    longest = 0
    current = 0

    for day in dates:
        value = values.get(day)

        if value is not None and value >= 1:
            current += 1
            longest = max(longest, current)
        else:
            current = 0

    return longest


def compare(variable, dates, observed, grid):
    obs_valid = sum(
        observed.get(d) is not None for d in dates
    )

    grid_valid = sum(
        grid.get(d) is not None for d in dates
    )

    matched = [
        d for d in dates
        if observed.get(d) is not None
        and grid.get(d) is not None
    ]

    print(f"\n  {variable}")
    print(f"    Observed days: {obs_valid}/{len(dates)}")
    print(f"    Grid days:     {grid_valid}/{len(dates)}")
    print(f"    Matched days:  {len(matched)}/{len(dates)}")

    if not matched:
        print("    No comparable data")
        return

    obs = np.array([observed[d] for d in matched])
    model = np.array([grid[d] for d in matched])

    difference = model - obs
    mae = np.mean(np.abs(difference))
    bias = np.mean(difference)

    if variable == "RRday":
        obs_sum = obs.sum() / 25.4
        grid_sum = model.sum() / 25.4

        print(f"    Observed precipitation: {obs_sum:.2f} in")
        print(f"    Gridded precipitation:  {grid_sum:.2f} in")

        if obs_sum > 0:
            error = (grid_sum / obs_sum - 1) * 100
            print(f"    Total bias: {error:+.1f}%")

        print(f"    Daily MAE: {mae:.2f} mm")

    elif variable == "Tday":
        print(f"    Observed mean: {obs.mean():.2f} C")
        print(f"    Gridded mean:  {model.mean():.2f} C")
        print(f"    Mean bias: {bias:+.3f} C")
        print(f"    Daily MAE: {mae:.3f} C")

    elif variable == "Snow":
        print(f"    Mean depth bias: {bias:+.2f} cm")
        print(f"    Daily depth MAE: {mae:.2f} cm")

        print(f"    Observed max: {obs.max() / 2.54:.2f} in")
        print(f"    Gridded max:  {model.max() / 2.54:.2f} in")

        print(
            f"    Observed cover days: {np.sum(obs >= 1)}"
        )
        print(
            f"    Gridded cover days:  {np.sum(model >= 1)}"
        )

        agreement = np.mean(
            (obs >= 1) == (model >= 1)
        ) * 100

        print(f"    Cover agreement: {agreement:.1f}%")

        print(
            "    Observed longest continuous cover: "
            f"{longest_cover(dates, observed)} days"
        )

        print(
            "    Gridded longest continuous cover: "
            f"{longest_cover(dates, grid)} days"
        )

    if len(matched) != len(dates):
        print("    NOTE: Incomplete matched year")


def main():
    started = time.perf_counter()

    for name, station in STATIONS.items():
        for year in YEARS:
            print("\n" + "=" * 65)
            print(f"{name} - {year} | FMISID: {station}")
            print("=" * 65)

            try:
                observed, (lat, lon) = get_observations(
                    station, year
                )

                dates = days_in_year(year)

                for variable, obs_name in VARIABLES.items():
                    try:
                        grid = get_grid(
                            station,
                            year,
                            variable,
                            lat,
                            lon,
                        )

                        compare(
                            variable,
                            dates,
                            observed.get(obs_name, {}),
                            grid,
                        )

                    except Exception as exc:
                        print(f"  FAILED {variable}: {exc}")

            except Exception as exc:
                print(f"  FAILED station-year: {exc}")

    print("\n" + "=" * 65)
    print(f"Cache directory: {CACHE}")
    print(f"Total elapsed: {time.perf_counter() - started:.2f} sec")


if __name__ == "__main__":
    main()
