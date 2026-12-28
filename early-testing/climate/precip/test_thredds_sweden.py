"""NGCD 26.09 OPeNDAP precipitation pilot. Python 3.13.
Install dependencies: python -m pip install netCDF4 numpy pyproj
Default: compare both variants for 1--7 January 1995 (FMI date labels).
No full raster downloads; preserve successful point samples and native metadata.
"""
import argparse
import json
import math
import time
from datetime import date, timedelta
from pathlib import Path

import numpy as np
from netCDF4 import Dataset, num2date
from pyproj import CRS, Transformer

VERSION = '26.09'
BASE = 'https://thredds.met.no/thredds/dodsC/ngcd'
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from common.paths import NGCD_CACHE

CACHE = NGCD_CACHE / VERSION / 'RR' / 'sweden'
# Historical FMI station coordinates, 1995, not town centroids.
STATIONS = {
    'Kiruna': (67.827, 20.3387),
    'Ostersund': (63.1981, 14.4869),
    'Stockholm': (59.3417, 18.0549),
}

# FMI January 1 window ends at 06 UTC January 2. NGCD uses ending-day labels.
# Check actual NetCDF timestamps/bounds before accepting the match.


def attrs(v):
    return {k: v.getncattr(k) for k in v.ncattrs()}


def serial(value):
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    return str(value)


def url_for(d, variant):
    return (f'{BASE}/version_{VERSION}/RR/type{variant}/{d:%Y/%m}/'
            f'NGCD_RR_type{variant}_version_{VERSION}_{d:%Y%m%d}.nc')


def axis(ds, var, direction):
    # Prefer CF metadata over hard-coded coordinate names.
    standard = 'projection_x_coordinate' if direction == 'X' else 'projection_y_coordinate'
    names = {'X': {'x', 'easting'}, 'Y': {'y', 'northing'}}[direction]
    for dim in var.dimensions:
        if dim not in ds.variables:
            continue
        v = ds.variables[dim]
        if v.ndim == 1 and (getattr(v, 'standard_name', '') == standard
                            or getattr(v, 'axis', '').upper() == direction
                            or dim.lower() in names):
            return v
    raise ValueError(f'Cannot identify {direction} coordinate from {var.dimensions}')


def metres_factor(v):
    u = getattr(v, 'units', '').lower().strip()
    if u in {'m', 'meter', 'meters', 'metre', 'metres'}:
        return 1.0
    if u in {'km', 'kilometer', 'kilometre', 'kilometers', 'kilometres'}:
        return 1000.0
    raise ValueError(f'Unrecognized coordinate units: {u!r}')


def get_crs(ds, var):
    mapping = getattr(var, 'grid_mapping', '').split()
    if mapping and mapping[0].rstrip(':') in ds.variables:
        meta = attrs(ds.variables[mapping[0].rstrip(':')])
        for key in ('crs_wkt', 'spatial_ref', 'proj4', 'proj4_string'):
            if key in meta:
                return CRS.from_user_input(meta[key]), meta
        return CRS.from_cf(meta), meta
    raise ValueError('No usable CF grid_mapping metadata; inspect printed variables')


def number_mm(value, units):
    if np.ma.is_masked(value):
        return None
    value = float(value)
    if not math.isfinite(value) or value < 0:
        return None
    u = units.lower().replace(' ', '').replace('**', '^')
    if u in {'mm', 'mm/day', 'mmd-1', 'mmday-1', 'mmday^-1', 'kgm-2', 'kgm^-2', 'kg/m^2'}:
        return value

    raise ValueError(f'Unexpected RR units {units!r}; do not assume conversion')


def sample(d, variant):
    path = CACHE / f'type{variant}_{d:%Y%m%d}.json'
    url = url_for(d, variant)
    if path.exists():
        record = json.loads(path.read_text(encoding='utf-8'))
        if (record.get('url') == url and record.get('stations') ==
                {k: list(v) for k, v in STATIONS.items()}):
            return record, True
    with Dataset(url) as ds:
        var = ds.variables.get('RR')
        if var is None:
            raise ValueError(f'RR not found: {list(ds.variables)}')
        print(f'    Dimensions: {var.dimensions}; shape: {var.shape}; units: {getattr(var, "units", None)}')
        print(f'    Variables: {list(ds.variables)}')
        x, y = axis(ds, var, 'X'), axis(ds, var, 'Y')
        xf, yf = metres_factor(x), metres_factor(y)
        xs, ys = np.asarray(x[:], dtype=float)*xf, np.asarray(y[:], dtype=float)*yf
        crs, mapping = get_crs(ds, var)
        tx = Transformer.from_crs('EPSG:4326', crs, always_xy=True)
        # Projected CRS axis units may differ from metres.
        cx = crs.axis_info[0].unit_conversion_factor
        cy = crs.axis_info[1].unit_conversion_factor
        t = next((ds.variables[n] for n in var.dimensions if n in ds.variables
                  and (n.lower() == 'time' or getattr(ds.variables[n], 'standard_name', '') == 'time')), None)
        if t is None or len(t) != 1:
            raise ValueError('Expected one daily time coordinate')
        calendar = getattr(t, 'calendar', 'standard')
        timestamp = num2date(t[0], t.units, calendar)
        print(f'    Time: {timestamp}; CRS: {crs.to_string()}')
        bounds = None
        if getattr(t, 'bounds', '') in ds.variables:
            b = ds.variables[t.bounds]
            bounds = list(map(str, num2date(np.asarray(b[:]).ravel(), getattr(b, 'units', t.units), calendar)))
            print(f'    Time bounds: {bounds}')
        if (timestamp.year, timestamp.month, timestamp.day, timestamp.hour) != (d.year, d.month, d.day, 6):
            print('    WARNING: Timestamp differs from documented ending-date at 06 UTC; verify alignment.')
        result = {'url': url, 'stations': STATIONS, 'date': d.isoformat(),
                  'timestamp': str(timestamp), 'bounds': bounds, 'rr_attributes': attrs(var),
                  'crs': mapping, 'global_attributes': attrs(ds), 'values': {}}
        units = getattr(var, 'units', '')
        for name, (lat, lon) in STATIONS.items():
            xp, yp = tx.transform(lon, lat)
            xp, yp = xp*cx, yp*cy
            if not (xs.min() <= xp <= xs.max() and ys.min() <= yp <= ys.max()):
                raise ValueError(f'{name} outside grid')
            ix, iy = int(np.argmin(abs(xs-xp))), int(np.argmin(abs(ys-yp)))
            index = tuple(ix if n == x.name else iy if n == y.name else 0 if n == t.name
                          else slice(None) for n in var.dimensions)
            vals = var[index]
            if np.size(vals) != 1:
                raise ValueError(f'Unexpected non-scalar data: {np.shape(vals)}')
            value = number_mm(np.ma.asarray(vals).reshape(-1)[0], units)
            result['values'][name] = {'mm': value, 'ix': ix, 'iy': iy, 'grid_x_m': xs[ix],
                                      'grid_y_m': ys[iy], 'distance_m': math.hypot(xs[ix]-xp, ys[iy]-yp)}
            print(f'    {name}: {value} mm; cell ({ix}, {iy}); distance {result["values"][name]["distance_m"]:.1f} m')
    CACHE.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(result, indent=2, default=serial), encoding='utf-8')
    tmp.replace(path)
    return result, False


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--days', type=int, choices=range(1, 366), default=7, metavar='1-365')
    args = p.parse_args()
    start = time.perf_counter()
    totals = {(name, v): [] for name in STATIONS for v in (1, 2)}
    for i in range(args.days):
        fmi_date = date(1993, 1, 1) + timedelta(days=i)
        d = fmi_date + timedelta(days=1)
        print(f'\nFMI date {fmi_date} | NGCD file date {d}')
        for variant in (1, 2):
            elapsed = time.perf_counter()
            print(f'  Type {variant}')
            try:
                record, cached = sample(d, variant)
            except Exception as e:
                print(f'    ERROR: {e}\n    URL: {url_for(d, variant)}')
                if i == 0:
                    print('Stopping first-day pilot. No missing values were replaced with zero.')
                    return
                continue
            for name, val in record['values'].items():
                if val['mm'] is not None:
                    totals[name, variant].append(val['mm'])
            print(f'    {"Cached" if cached else "Fetched"}: {time.perf_counter()-elapsed:.2f} sec')
    print('\nTotals (partial when valid days are fewer than requested)')
    for name in STATIONS:
        for v in (1, 2):
            vals = totals[name, v]
            total = f'{sum(vals)/25.4:.3f} in' if vals else 'unavailable'
            print(f'  {name:12s} Type {v}: {total:>12s}; {len(vals)}/{args.days} days')
    print(f'Cache: {CACHE}\nElapsed: {time.perf_counter()-start:.2f} sec')


if __name__ == '__main__':
    main()
