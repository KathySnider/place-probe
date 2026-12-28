"""Compare Frost, seNorge rr, and CHELSA V2.1 daily total precipitation.

Usage:
    python test_norway_prcp.py
    python test_norway_prcp.py --month 1
    python test_norway_prcp.py --year 2020
Dependencies: requests, rasterio, pyproj
Requires FROST_CLIENT_ID in the environment.
All calculations use mm water; report totals in inches.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from common.paths import CHELSA_CACHE

import argparse
import calendar
import csv
import math
import os
import time
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
import requests
import rasterio
from pyproj import Transformer
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

FROST = "https://frost.met.no"
NVE = "https://gts.nve.no/api/GridTimeSeries"
CHELSA = "https://zhc-c.s3.cloud.switch.ch/chelsadailypr/chelsa/global/daily/pr"
ELEMENT = "sum(precipitation_amount P1D)"
TESTS = [
    ("Tromso", "SN90450", 1991),
    ("Tromso", "SN90450", 2005),
    ("Tromso", "SN90450", 2010),
    ("Bergen - Florida", "SN50540", 2010),
]
CACHE = CHELSA_CACHE / "norway_chelsa_prcp_cache.csv"
FIELDS = ["date", "station", "lat", "lon", "pr_mm"]
TRANSFORM = Transformer.from_crs("EPSG:4326", "EPSG:25833", always_xy=True)
SESSION = requests.Session()
SESSION.mount("https://", HTTPAdapter(max_retries=Retry(
    total=3, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504],
    allowed_methods=["GET"]
)))


def json_get(url, params=None, auth=None):
    r = SESSION.get(url, params=params, auth=auth, timeout=(15, 90))
    r.raise_for_status()
    return r.json()


def station_info(station, auth):
    payload = json_get(FROST + "/sources/v0.jsonld",
                       {"ids": station}, auth)
    src = next(s for s in payload["data"] if s["id"] == station)
    lon, lat = src["geometry"]["coordinates"][:2]
    x, y = TRANSFORM.transform(lon, lat)
    print(f"{src['name']}: {lat:.5f}, {lon:.5f}; "
          f"station elevation {src.get('masl', '?')} m; UTM {round(x)}, {round(y)}")
    return lat, lon, round(x), round(y)


def dates_between(start, end):
    return [start + timedelta(days=i) for i in range((end - start).days + 1)]


def number(v):
    try:
        n = float(v)
        return n if math.isfinite(n) else None
    except (TypeError, ValueError):
        return None


def get_frost(station, start, end, auth):
    # PT6H daily precipitation is labeled by the date the 24h period ends.
    payload = json_get(FROST + "/observations/v0.jsonld", {
        "sources": station + ":0",
        "elements": ELEMENT,
        "referencetime": f"{start}/{end + timedelta(days=1)}",
        "timeoffsets": "PT6H",
        "timeresolutions": "P1D",
    }, auth)
    rows = defaultdict(list)
    for row in payload["data"]:
        d = date.fromisoformat(row["referenceTime"][:10])
        if not start <= d <= end:
            continue
        for obs in row["observations"]:
            if obs["elementId"] != ELEMENT:
                continue
            if obs.get("timeOffset") != "PT6H" or obs.get("timeResolution") != "P1D":
                continue
            if obs.get("unit") != "mm":
                raise ValueError(f"Unexpected Frost unit: {obs.get('unit')}")
            v = number(obs.get("value"))
            # Frost documents -1 for this element as no precipitation.
            if v == -1:
                v = 0.0
            if v is not None and v >= 0:
                rows[d].append((v, obs.get("qualityCode")))
    duplicates = sum(len(values) > 1 for values in rows.values())
    if duplicates:
        print(f"  Frost duplicate dates excluded: {duplicates}")
    data = {d: values[0] for d, values in rows.items() if len(values) == 1}
    return {d: v for d, (v, q) in data.items()}, {d: q for d, (v, q) in data.items()}


def get_nve(x, y, start, end):
    url = f"{NVE}/{x}/{y}/{start}/{end}/rr.json"
    j = json_get(url)
    if j["Unit"] != "mm" or j["TimeResolution"] != 1440:
        raise ValueError(f"Unexpected seNorge metadata: {j['Unit']}, {j['TimeResolution']}")
    first = datetime.strptime(j["StartDate"], "%d.%m.%Y %H:%M:%S")
    print(f"  seNorge: {j.get('FullName')} | Grid elevation: {j.get('Altitude')} m | "
          f"{j['StartDate']} to {j['EndDate']}")
    if first.hour != 6 or first.minute != 0:
        raise ValueError("Unexpected seNorge daily time")
    result = {}
    nodata = number(j["NoDataValue"])
    for i, raw in enumerate(j["Data"]):
        d = first.date() + timedelta(days=i)
        v = number(raw)
        if start <= d <= end and v is not None and v >= 0 and v != nodata:
            result[d] = v
    return result


def key(d, station, lat, lon):
    return (str(d), station, f"{lat:.8f}", f"{lon:.8f}")


def load_cache():
    cache = {}
    if CACHE.exists():
        with CACHE.open(newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                v = number(r["pr_mm"])
                if v is not None and v >= 0:
                    cache[(r["date"], r["station"], r["lat"], r["lon"])] = v
    return cache


def chelsa_for_date(d, locations):
    # Each date is opened once, even when two stations need that date.
    url = f"{CHELSA}/{d.year}/CHELSA_pr_{d:%d_%m_%Y}_V.2.1.tif"
    result = {}
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
                      CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
                      GDAL_HTTP_CONNECTTIMEOUT="15", GDAL_HTTP_TIMEOUT="60",
                      GDAL_HTTP_MAX_RETRY="2", GDAL_HTTP_RETRY_DELAY="2"):
        with rasterio.open("/vsicurl/" + url) as ds:
            if ds.crs is None:
                raise ValueError("CHELSA raster has no CRS")

            transformer = Transformer.from_crs(
                "EPSG:4326",
                ds.crs.to_wkt(),
                always_xy=True
            )

            scale, offset = ds.scales[0], ds.offsets[0]
            if not math.isclose(scale, 0.1) or not math.isclose(offset, 0):
                raise ValueError(f"Unexpected CHELSA scale/offset: {scale}/{offset}")
            points = [
                transformer.transform(lon, lat)
                for _, lat, lon in locations
            ]                     
            
            for (station, lat, lon), sample in zip(
                    locations, ds.sample(points, indexes=1, masked=True)):
                if np.ma.is_masked(sample[0]):
                    continue
                raw = number(sample[0])
                if raw is None or raw == ds.nodata:
                    continue
                v = raw * scale + offset
                if v >= 0:
                    result[key(d, station, lat, lon)] = v
    return result


def fetch_chelsa(required, cache):
    failed = []
    uncached = {d: [p for p in points if key(d, *p) not in cache]
                for d, points in required.items()}
    pending = [(d, ps) for d, ps in sorted(uncached.items()) if ps]
    print(f"CHELSA: {len(pending)} raster dates remaining; "
          f"{len(required) - len(pending)} fully cached.")
    last_month = None
    new_file = not CACHE.exists() or CACHE.stat().st_size == 0
    with CACHE.open("a", newline="", encoding="utf-8") as f:
        out = csv.writer(f)
        if new_file:
            out.writerow(FIELDS)
        for i, (d, points) in enumerate(pending, 1):
            if (d.year, d.month) != last_month or i % 15 == 0:
                print(f"  Fetching {d} ({i}/{len(pending)})", flush=True)
                last_month = (d.year, d.month)
            try:
                values = chelsa_for_date(d, points)
            except (rasterio.errors.RasterioError, OSError) as exc:
                print(f"  CHELSA failed {d}: {exc}", flush=True)
                failed.append(d)
                continue
            for k, value in values.items():
                out.writerow([*k, value])
                cache[k] = value
            f.flush()
    if failed:
        print(f"CHELSA failed raster dates: {len(failed)} (retry on next run)")
    return cache


def total(data, days):
    return sum(data[d] for d in days if d in data) / 25.4


def pct(model, obs):
    return f"{(model / obs - 1) * 100:+.1f}%" if obs > 0 else "n/a"


def compare(label, days, frost, nve, chelsa, quality):
    # Use common valid dates for all three, separately report source coverage.
    common = [d for d in days if d in frost and d in nve and d in chelsa]
    o, n, c = (total(data, common) for data in (frost, nve, chelsa))
    counts = "/".join(str(sum(d in data for d in days)) for data in (frost, nve, chelsa))
    if not common:
        print(f"{label:9} {'--':>8} {'--':>8} {'--':>8} {'--':>8} {'--':>8}"
              f" {0:>4}/{len(days):<3} {counts}")
        return
    print(f"{label:9} {o:8.2f} {n:8.2f} {c:8.2f} {pct(n,o):>8} {pct(c,o):>8}"
          f" {len(common):>4}/{len(days):<3} {counts}")


def report(name, year, days, frost, nve, chelsa, quality):
    print("\n" + "=" * 86)
    print(f"{name} - {year} | {days[0]} through {days[-1]}")
    print(f"Frost quality codes: {dict(Counter(quality.values()))}")
    print("Totals: inches of water equivalent, common valid date labels only.")
    print("Period       Frost  seNorge   CHELSA   NVE %    CH %     Matched   F/N/C days")
    for m in sorted({d.month for d in days}):
        compare(calendar.month_abbr[m], [d for d in days if d.month == m],
                frost, nve, chelsa, quality)
    compare("Total", days, frost, nve, chelsa, quality)
    q0 = [d for d in days if quality.get(d) in (0, "0")]
    if q0:
        compare("Quality 0", q0, frost, nve, chelsa, quality)
    print("\nIndependent source totals (partial if not all days available):")
    for source, data in (("Frost", frost), ("seNorge rr", nve), ("CHELSA pr", chelsa)):
        count = sum(d in data for d in days)
        print(f"  {source:12} {total(data, days):8.2f} in   {count}/{len(days)} days"
              + ("  PARTIAL" if count != len(days) else ""))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--year", type=int, choices=[1991, 2005, 2010])
    parser.add_argument("--month", type=int, choices=range(1, 13))
    args = parser.parse_args()
    client_id = os.environ.get("FROST_CLIENT_ID")
    if not client_id:
        raise SystemExit("Set FROST_CLIENT_ID before running.")
    auth = (client_id, "")
    started = time.monotonic()
    tests = [t for t in TESTS if args.year is None or t[2] == args.year]
    locations = {}
    records = []
    required = defaultdict(list)
    for name, station, year in tests:
        if station not in locations:
            locations[station] = station_info(station, auth)
        lat, lon, x, y = locations[station]
        month = args.month
        start = date(year, month or 1, 1)
        end = date(year, month or 12, calendar.monthrange(year, month or 12)[1])
        days = dates_between(start, end)
        print(f"Fetching Frost and seNorge: {name} {start} through {end}")
        frost, quality = get_frost(station, start, end, auth)
        nve = get_nve(x, y, start, end)
        records.append((name, station, year, days, lat, lon, frost, nve, quality))
        for d in days:
            required[d].append((station, lat, lon))
    cache = fetch_chelsa(required, load_cache())
    for name, station, year, days, lat, lon, frost, nve, quality in records:
        chelsa = {d: cache[key(d, station, lat, lon)] for d in days
                  if key(d, station, lat, lon) in cache}
        report(name, year, days, frost, nve, chelsa, quality)
    print("\nFrost and seNorge use 06 UTC ending-day labels.")
    print("CHELSA uses file dates; its exact precipitation accumulation boundary")
    print("has not been verified. Treat monthly/annual comparisons as screening,")
    print("not exact daily event validation. Frost may also feed seNorge.")
    print(f"\nCache: {CACHE}")
    print(f"Elapsed: {time.monotonic() - started:.1f} sec")


if __name__ == "__main__":
    main()
