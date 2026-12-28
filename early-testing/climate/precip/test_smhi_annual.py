"""SMHI station archives versus SMHIGridClim (daily 2.5 km grid).
Run alongside test_smi_archives.py, using its smhi_cache directory.
Requires: numpy, xarray, h5netcdf, h5py, fsspec, aiohttp, pyproj
"""
import argparse
import calendar
import csv
import json
import math
import time
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

import fsspec
import numpy as np
import xarray as xr
from pyproj import CRS, Transformer

ROOT = Path(__file__).resolve().parent
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from common.paths import SMHI_STATION_CACHE, SMHI_GRID_CACHE, SMHI_DERIVED_CACHE

STATION_CACHE = SMHI_STATION_CACHE
GRID_CACHE = SMHI_GRID_CACHE
BASE = "https://opendata-download-metanalys.smhi.se/gridclim"
VERSION = 1
STATIONS = {
    "180940": ("Kiruna Airport", 67.8270, 20.3387, 442.0),
    "134110": ("Ostersund-Froson Airport", 63.1981, 14.4869, 375.8),
    "98210": ("Stockholm-Observatoriekullen", 59.3417, 18.0549, 43.133),
}
VARIABLES = {
    "snd": "snow_depth",
    "pr": "precipitation",
    "tas": "temperature",
}
YEARS = (1984, 1990, 1993)
MM_PER_INCH = 25.4
CM_PER_INCH = 2.54


def dates_for_year(year):
    start = date(year, 1, 1)
    return [start + timedelta(days=i) for i in range(365 + calendar.isleap(year))]


def station_file(station, variable):
    path = STATION_CACHE / f"{station}_{VARIABLES[variable]}.csv"
    if not path.is_file():
        raise FileNotFoundError(f"Missing archive: {path}")
    return path


def read_station(station, variable):
    """Return date -> (normalized value, quality, raw value, start, end).
    Normalize to cm, mm, degC. Keep special depth codes in raw field.
    Conflicting duplicate dates are excluded rather than arbitrarily selected.
    """
    path = station_file(station, variable)
    records = {}
    conflicts = set()
    rejected = Counter()
    header_found = False
    with path.open(encoding="utf-8-sig", newline="") as file:
        for row in csv.reader(file, delimiter=";"):
            if not row:
                continue
            if row[0].strip() in ("Datum", "Från Datum Tid (UTC)"):
                header_found = True
                continue
            if not header_found or len(row) < (4 if variable == "snd" else 5):
                continue
            try:
                if variable == "snd":
                    day = date.fromisoformat(row[0].strip())
                    raw = float(row[2].replace(",", "."))
                    flag = row[3].strip()
                    start = end = f"{day} {row[1].strip()}"
                else:
                    day = date.fromisoformat(row[2].strip())
                    raw = float(row[3].replace(",", "."))
                    flag = row[4].strip()
                    start, end = row[0].strip(), row[1].strip()
            except ValueError:
                rejected["unparseable rows"] += 1
                continue
            if not math.isfinite(raw):
                rejected["nonfinite"] += 1
                continue
            if flag not in ("G", "Y"):
                rejected[f"quality {flag!r}"] += 1
                continue
            if variable == "snd":
                # -0.01 m encodes trace (<0.5 cm); -0.02 m patchy cover.
                # Both are zero for the >=1 cm threshold and a zero proxy
                # for depth statistics, not an assertion of no snow anywhere.
                if raw in (-0.01, -0.02):
                    val = 0.0
                elif raw < 0 or raw > 3:
                    rejected[f"invalid depth {raw}"] += 1
                    continue
                else:
                    val = raw * 100
            elif variable == "pr":
                if raw < 0:
                    rejected[f"negative precipitation {raw}"] += 1
                    continue
                val = raw
            else:
                if not -100 <= raw <= 70:
                    rejected[f"invalid temperature {raw}"] += 1
                    continue
                val = raw
            rec = (val, flag, raw, start, end)
            if day in conflicts:
                continue
            if day in records:
                old = records[day]
                if (old[2], old[3], old[4]) != (raw, start, end):
                    conflicts.add(day)
                    del records[day]
                elif flag == "G":
                    records[day] = rec
            else:
                records[day] = rec
    if not header_found:
        raise ValueError(f"Could not find daily data header in {path}")
    if rejected or conflicts:
        print(f"  {station} {variable}: archive rejected={dict(rejected)}, "
              f"conflicting dates={len(conflicts)}")
    return records


def url_for(variable, year, month):
    last = calendar.monthrange(year, month)[1]
    a, b = f"{year}{month:02d}01", f"{year}{month:02d}{last:02d}"
    return (f"{BASE}/{variable}/{variable}_NORDIC-3_SMHI-UERRA-Harmonie_"
            f"RegRean_v1_Gridpp_v1.0.1_day_{a}-{b}.nc")


def timestamp_string(value):
    return np.datetime_as_string(np.datetime64(value, "s"), unit="s")


def temporal_metadata(ds, variable):
    """Use actual accumulation-period start date for flux/mean variables."""
    ts = np.asarray(ds["time"].values)
    if not np.issubdtype(ts.dtype, np.datetime64) or np.isnat(ts).any():
        raise ValueError(f"Unexpected decoded time dtype: {ts.dtype}")
    if variable == "snd":
        labels = ts.astype("datetime64[D]")
        start = end = ts
        seconds = np.ones(len(ts))
    else:
        bounds_name = ds["time"].attrs.get("bounds", "time_bnds")
        if bounds_name not in ds:
            raise ValueError("Missing time bounds; cannot verify daily periods.")
        bounds = np.asarray(ds[bounds_name].transpose("time", ...).values)
        if bounds.shape != (len(ts), 2) or not np.issubdtype(bounds.dtype, np.datetime64):
            raise ValueError(f"Unexpected time bounds: {bounds.shape}, {bounds.dtype}")
        start, end = bounds[:, 0], bounds[:, 1]
        if np.isnat(bounds).any():
            raise ValueError("Invalid time bounds")
        seconds = (end - start) / np.timedelta64(1, "s")
        if not np.all(seconds == 86400):
            raise ValueError(f"Unexpected daily period duration: {np.unique(seconds)}")
        labels = start.astype("datetime64[D]")
    if len(set(labels.tolist())) != len(labels):
        raise ValueError("Duplicate GridClim date labels")
    return [str(v) for v in labels], start, end, seconds


def unit_transform(values, units, variable, seconds):
    units = units.strip()
    vals = np.asarray(values, dtype=float)
    if variable == "snd":
        if units != "m":
            raise ValueError(f"Unexpected snow unit: {units!r}")
        vals = vals * 100
        valid = (vals >= 0) & (vals <= 3000)
    elif variable == "pr":
        if units.replace(" ", "").replace("**", "").replace("^", "") != "kgm-2s-1":
            raise ValueError(f"Unexpected precipitation unit: {units!r}")
        vals = vals * seconds  # kg/m^2 = mm liquid-water equivalent
        valid = vals >= 0
        valid &= vals <= 3000
    else:
        if units not in ("K", "kelvin", "Kelvin"):
            raise ValueError(f"Unexpected temperature unit: {units!r}")
        vals = vals - 273.15
        valid = (vals >= -100) & (vals <= 70)
    return [float(v) if ok and math.isfinite(v) else None
            for v, ok in zip(vals, valid)]


def fetch_month(variable, year, month, refresh=False):
    GRID_CACHE.mkdir(exist_ok=True)
    path = GRID_CACHE / f"{variable}_{year}-{month:02d}.json"
    url = url_for(variable, year, month)
    coords = {k: list(v[1:3]) for k, v in STATIONS.items()}
    if path.exists() and not refresh:
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
            if (saved["version"] == VERSION and saved["url"] == url
                    and saved["coordinates"] == coords
                    and set(saved["stations"]) == set(STATIONS)):
                return saved, True
        except (ValueError, KeyError, TypeError):
            pass
    t0 = time.monotonic()
    # Fetch point data remotely; do not download the entire NetCDF.
    block = 65536 if variable == "tas" else 1024 * 1024
    with fsspec.open(url, mode="rb", block_size=block,
                     cache_type="blockcache") as remote:
        with xr.open_dataset(remote, engine="h5netcdf", decode_times=True) as ds:
            da = ds[variable]
            if set(da.dims) != {"time", "y", "x"}:
                raise ValueError(f"Unexpected {variable} dimensions: {da.dims}")
            units = da.attrs["units"]
            mapping = da.attrs.get("grid_mapping", "lambert_conformal_conic")
            attrs = ds[mapping].attrs
            if "crs_wkt" in attrs:
                crs = CRS.from_wkt(attrs["crs_wkt"])
            else:
                crs = CRS.from_cf(attrs)
            transform = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
            x, y = np.asarray(ds.x.values), np.asarray(ds.y.values)
            labels, starts, ends, seconds = temporal_metadata(ds, variable)
            data = {"version": VERSION, "url": url, "coordinates": coords,
                    "raw_units": units, "dates": labels,
                    "start": [timestamp_string(v) for v in starts],
                    "end": [timestamp_string(v) for v in ends],
                    "stations": {}}
            for station, (_, lat, lon, elev) in STATIONS.items():
                px, py = transform.transform(lon, lat)
                if not (min(x) <= px <= max(x) and min(y) <= py <= max(y)):
                    raise ValueError(f"Station {station} outside GridClim grid")
                ix, iy = int(np.argmin(abs(x-px))), int(np.argmin(abs(y-py)))
                vals = da.isel(x=ix, y=iy).transpose("time").values
                data["stations"][station] = {
                    "grid_x": float(x[ix]), "grid_y": float(y[iy]),
                    "distance_m": math.hypot(x[ix]-px, y[iy]-py),
                    "values": unit_transform(vals, units, variable, seconds),
                }
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, allow_nan=False), encoding="utf-8")
    tmp.replace(path)
    print(f"    {data['start'][0]} to {data['end'][-1]} | "
          f"{units} | {time.monotonic()-t0:.1f}s", flush=True)
    return data, False


def collect_year(variable, year, refresh):
    result = {s: {} for s in STATIONS}
    distances = {s: set() for s in STATIONS}
    failed = []

    def add_month(y, m):
        print(f"  {variable} {y}-{m:02d}", end="", flush=True)
        try:
            data, cached = fetch_month(variable, y, m, refresh)
        except (ValueError, KeyError, TypeError):
            raise  # schema/unit errors require investigation, not repeated requests
        except Exception as exc:
            print(f" FAILED: {type(exc).__name__}: {exc}", flush=True)
            failed.append(f"{y}-{m:02d}")
            return
        if cached:
            print(" cached", flush=True)
        else:
            print("    saved", flush=True)
        for sid, info in data["stations"].items():
            distances[sid].add(round(info["distance_m"], 1))
            for d, val, start, end in zip(data["dates"], info["values"],
                                          data["start"], data["end"]):
                day = date.fromisoformat(d)
                if day.year != year or val is None:
                    continue
                rec = (val, start, end)
                if day in result[sid] and result[sid][day] != rec:
                    raise ValueError(f"Conflicting grid date {sid}, {variable}, {day}")
                result[sid][day] = rec

    for month in range(1, 13):
        add_month(year, month)
    # A file may label precip by its ending day while its bounds start on
    # the previous day; recover Dec 31 from next January in that case.
    if any(date(year, 12, 31) not in v for v in result.values()) and not failed:
        if variable != "snd":
            add_month(year+1, 1)
    if failed:
        print(f"  Missing grid months (retry next run): {', '.join(failed)}")
    return result, distances


def longest_cover(values):
    """Return longest contiguous run of >=1 cm; gaps break a run."""
    longest = current = 0
    prev = None
    for day, value in sorted(values.items()):
        if value >= 1:
            current = current + 1 if prev and day-prev == timedelta(days=1) else 1
            longest = max(longest, current)
        else:
            current = 0
        prev = day
    return longest


def summary(variable, days, obs, grid):
    total = len(days)
    matched = sorted(set(obs) & set(grid))
    good = [d for d in matched if obs[d][1] == "G"]
    print(f"    Observed: {len(obs)}/{total} | Grid: {len(grid)}/{total} | "
          f"Matched: {len(matched)}/{total} | Matched G: {len(good)}")
    print(f"    Observation flags: {dict(Counter(v[1] for v in obs.values()))}")
    if variable == "snd":
        codes = Counter(v[2] for v in obs.values() if v[2] < 0)
        print(f"    Special snow-depth codes (raw m): {dict(codes)}")
        print("    Missing observation days by month:",
              " ".join(f"{m:02d}:{sum(d.month == m and d not in obs for d in days)}"
                       for m in range(1, 13)))
        for label, values in (("Observed", obs), ("Grid", grid)):
            raw = {d: v[0] for d, v in values.items()}
            if raw:
                print(f"    {label} independent: max {max(raw.values())/CM_PER_INCH:.2f} in; "
                      f"cover >=1 cm {sum(x >= 1 for x in raw.values())}/{len(raw)} valid days; "
                      f"longest run {longest_cover(raw)} days (calendar-year limited)")
    else:
        for label, values in (("Observed", obs), ("Grid", grid)):
            if values:
                a = np.array([v[0] for v in values.values()])
                independent = a.sum()/MM_PER_INCH if variable == "pr" else a.mean()
                print(f"    {label} independent: {independent:.2f} "
                      f"{'in water' if variable == 'pr' else 'degC mean'} "
                      f"{'(PARTIAL)' if len(values) != total else ''}")
    if variable == "snd":
        print("    Observation times (UTC):",
              dict(Counter(v[3][-8:] for v in obs.values())))
        print("    Grid observation times (UTC):",
              dict(Counter(v[1][-8:] for v in grid.values())))
    else:
        print("    Observed UTC period start/end:",
              dict(Counter((v[3][-8:], v[4][-8:]) for v in obs.values())))
        print("    Grid UTC period start/end:",
              dict(Counter((v[1][-8:], v[2][-8:]) for v in grid.values())))
    for name, sample in (("All accepted (G/Y)", matched), ("G only", good)):
        if not sample:
            continue
        a = np.array([obs[d][0] for d in sample])
        b = np.array([grid[d][0] for d in sample])
        print(f"    {name}: {len(sample)} date labels")
        if variable == "snd":
            print(f"      Depth bias: {(b-a).mean():+.2f} cm | MAE: {abs(b-a).mean():.2f} cm")
            print(f"      Max depth: observed {a.max()/CM_PER_INCH:.2f} in, "
                  f"grid {b.max()/CM_PER_INCH:.2f} in")
            print(f"      Cover days: observed {sum(a>=1)}, grid {sum(b>=1)} | "
                  f"agreement {100*np.mean((a>=1)==(b>=1)):.1f}%")
        elif variable == "pr":
            bias = f"{100*(b.sum()-a.sum())/a.sum():+.1f}%" if a.sum() else "undefined"
            print(f"      PRCP: observed {a.sum()/MM_PER_INCH:.2f} in, "
                  f"grid {b.sum()/MM_PER_INCH:.2f} in | bias {bias}")
            print(f"      Daily MAE: {abs(b-a).mean():.2f} mm")
        else:
            print(f"      Mean: observed {a.mean():.2f} C, grid {b.mean():.2f} C | "
                  f"bias {(b-a).mean():+.2f} C | MAE {abs(b-a).mean():.2f} C")
    if len(matched) != total:
        print("    NOTE: incomplete matched year; no missing values replaced by zero.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--year", type=int, choices=YEARS, action="append",
                        help="Run only specified year(s). Default: all three.")
    parser.add_argument("--refresh", action="store_true",
                        help="Re-fetch grid extracts, ignoring existing caches.")
    parser.add_argument("--variable", choices=VARIABLES, action="append",
                        help="Optional subset; default: snd, pr, tas.")
    args = parser.parse_args()
    years = sorted(set(args.year or YEARS))
    variables = list(dict.fromkeys(args.variable or VARIABLES))
    t0 = time.monotonic()
    obs = {(s, v): read_station(s, v) for s in STATIONS for v in variables}
    print("\nDate-label comparisons; UTC intervals are printed to reveal mismatches.")
    print("GridClim incorporates observations; this is agreement, not independent validation.")
    print("Snow depth is NOT accumulated snowfall. G/Y are retained separately.\n")
    output = SMHI_DERIVED_CACHE / "smhi_annual_daily.csv"
    if len(years) != len(YEARS) or len(variables) != len(VARIABLES):
        output = SMHI_DERIVED_CACHE / ("smhi_daily_" + "-".join(map(str, years)) + "_"
                         + "-".join(variables) + ".csv")

    with output.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["station", "year", "date", "variable", "unit",
                         "station_elevation_m", "station_value", "station_quality",
                         "station_raw", "station_start_utc", "station_end_utc",
                         "grid_value", "grid_start_utc", "grid_end_utc"])
        for year in years:
            print(f"\n{'='*72}\nFetching GridClim {year}", flush=True)
            days = dates_for_year(year)
            for variable in variables:
                grid, distances = collect_year(variable, year, args.refresh)
                for sid, (name, lat, lon, elev) in STATIONS.items():
                    observed = {d: obs[sid, variable][d] for d in days
                                if d in obs[sid, variable]}
                    print(f"\n{name} - {year} | {VARIABLES[variable]} | {elev} m")
                    print(f"    Station {lat}, {lon}; grid center distance(s): "
                          f"{sorted(distances[sid])} m")
                    summary(variable, days, observed, grid[sid])
                    unit = {"snd": "cm", "pr": "mm", "tas": "degC"}[variable]
                    for day in days:
                        writer.writerow([sid, year, day, variable, unit, elev,
                                         *observed.get(day, ("",)*5),
                                         *grid[sid].get(day, ("",)*3)])
                file.flush()
    print(f"\nDaily results: {output}")
    print(f"Grid cache: {GRID_CACHE}")
    print(f"Elapsed: {time.monotonic()-t0:.1f} sec")


if __name__ == "__main__":
    main()
