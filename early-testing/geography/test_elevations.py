import json
import math
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.paths import CACHE_ROOT, OSM_CACHE, GHSL_CACHE
from common.us_test_places import PLACES

URL = "https://epqs.nationalmap.gov/v1/json"

CACHE = CACHE_ROOT / "usgs"
CACHE.mkdir(parents=True, exist_ok=True)

osm = json.loads(
    (OSM_CACHE / "us_test_place_nodes.json")
    .read_text(encoding="utf-8")
)

nodes = {e["id"]: e for e in osm["elements"]}

centers = json.loads(
    (GHSL_CACHE / "us_test_population_centers_2020.json")
    .read_text(encoding="utf-8")
)["centers"]

session = requests.Session()


def elevation(geoid, method, lat, lon):

    path = CACHE / f"{geoid}_{method}.json"

    params = {
        "x": lon,
        "y": lat,
        "units": "Feet",
        "wkid": 4326,
        "includeDate": "true",
    }

    record = None

    if path.exists():
        cached = json.loads(path.read_text(encoding="utf-8"))

        if cached["params"] == params and cached["source"] == URL:
            record = cached

    if record is None:

        response = session.get(
            URL, params=params, timeout=60
        )
        response.raise_for_status()

        record = {
            "source": URL,
            "params": params,
            "response": response.json(),
        }

        value = float(record["response"]["value"])

        if not math.isfinite(value) or value == -1000000:
            raise ValueError(f"No elevation: {geoid} {method}")

        path.write_text(
            json.dumps(record, indent=2),
            encoding="utf-8",
        )

        time.sleep(0.25)

    return float(record["response"]["value"])


print("All elevations in feet\n")

print(
    f"{'Town':14s} {'Picker':>9s} {'Census':>9s}"
    f" {'OSM':>9s} {'Pop center':>11s} {'Change':>9s}",
    flush=True,
)

for place in PLACES:

    node = nodes[place.osm_node_id]
    center = centers[place.name]

    census_ft = elevation(
        place.geoid, "census",
        place.census_lat, place.census_lon,
    )

    osm_ft = elevation(
        place.geoid, "osm",
        node["lat"], node["lon"],
    )

    pop_ft = elevation(
        place.geoid, "population",
        center["latitude"], center["longitude"],
    )

    print(
        f"{place.name:14s}"
        f" {place.picker_elevation_ft:9.1f}"
        f" {census_ft:9.1f}"
        f" {osm_ft:9.1f}"
        f" {pop_ft:11.1f}"
        f" {pop_ft - census_ft:+9.1f}",
        flush=True,
    )

print(f"\nCache: {CACHE}")
import json
import sys
import zipfile
from pathlib import Path

import numpy as np
import requests
from pyproj import Transformer
from rasterio.io import ZipMemoryFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.paths import CACHE_ROOT, OSM_CACHE, GHSL_CACHE
from common.us_test_places import PLACES

BASE = (
    "https://ftp.prism.oregonstate.edu/"
    "normals/us/800m"
)

CACHE = CACHE_ROOT / "prism"
CACHE.mkdir(parents=True, exist_ok=True)

osm = json.loads(
    (OSM_CACHE / "us_test_place_nodes.json")
    .read_text(encoding="utf-8")
)

nodes = {e["id"]: e for e in osm["elements"]}

centers = json.loads(
    (GHSL_CACHE / "us_test_population_centers_2020.json")
    .read_text(encoding="utf-8")
)["centers"]

VARIABLES = {
    "ppt": "Annual precipitation (inches)",
    "tmean": "Annual mean temperature (Fahrenheit)",
}

METHODS = ["census", "osm", "population"]


def get_archive(var):

    filename = f"prism_{var}_us_30s_2020_avg_30y.zip"
    path = CACHE / filename

    if path.exists():

        if not zipfile.is_zipfile(path):
            raise ValueError(f"Invalid cached archive: {path}")

        print(f"Cached: {filename}")
        return path

    url = f"{BASE}/{var}/monthly/{filename}"
    tmp = path.with_suffix(".tmp")

    print(f"Downloading: {filename}", flush=True)

    with requests.get(url, stream=True, timeout=180) as response:
        response.raise_for_status()

        with tmp.open("wb") as file:
            for chunk in response.iter_content(1024 * 1024):
                file.write(chunk)

    if not zipfile.is_zipfile(tmp):
        raise ValueError(f"Invalid downloaded archive: {tmp}")

    tmp.replace(path)

    print(f"Downloaded: {path.stat().st_size / 1024**2:.1f} MiB")

    return path


def convert(var, value):

    if var == "ppt":
        return value / 25.4

    return value * 9 / 5 + 32


results = {}

for var, title in VARIABLES.items():

    path = get_archive(var)

    with zipfile.ZipFile(path) as archive:
        raster = next(
            name for name in archive.namelist()
            if name.lower().endswith((".tif", ".bil"))
        )

    with ZipMemoryFile(path.read_bytes()) as z:
        with z.open(raster) as src:

            print(f"\nRaster: {raster}")
            print(f"CRS: {src.crs}")
            print(f"Resolution: {src.res}")
            print(f"NoData: {src.nodata}")

            transform = Transformer.from_crs(
                "EPSG:4326", src.crs, always_xy=True
            )

            print(f"\n{title}\n")

            print(
                f"{'Town':14s} {'Census':>9s} {'OSM':>9s}"
                f" {'Pop center':>11s} {'Change':>9s}"
            )

            for place in PLACES:

                node = nodes[place.osm_node_id]
                center = centers[place.name]

                points = {
                    "census": (
                        place.census_lat,
                        place.census_lon,
                    ),
                    "osm": (
                        node["lat"],
                        node["lon"],
                    ),
                    "population": (
                        center["latitude"],
                        center["longitude"],
                    ),
                }

                values = {}
                records = {}

                for method, (lat, lon) in points.items():

                    x, y = transform.transform(lon, lat)

                    row, col = src.index(x, y)

                    value = next(
                        src.sample([(x, y)], masked=True)
                    )[0]

                    if (
                        np.ma.is_masked(value)
                        or not np.isfinite(value)
                    ):
                        values[method] = None
                        records[method] = None
                        continue

                    raw = float(value)

                    values[method] = convert(var, raw)

                    records[method] = {
                        "latitude": lat,
                        "longitude": lon,
                        "value": raw,
                        "cell": [int(row), int(col)],
                    }

                results.setdefault(place.name, {})[var] = records

                if any(v is None for v in values.values()):
                    print(f"{place.name:14s} Incomplete data")
                    continue

                delta = values["population"] - values["census"]

                print(
                    f"{place.name:14s}"
                    f" {values['census']:9.2f}"
                    f" {values['osm']:9.2f}"
                    f" {values['population']:11.2f}"
                    f" {delta:+9.2f}"
                )

    print()

path = CACHE / "us_test_location_comparison_1991-2020.json"

path.write_text(
    json.dumps({
        "source": BASE,
        "period": "1991-2020",
        "resolution": "30 arcseconds",
        "units": {
            "ppt": "mm",
            "tmean": "degC",
        },
        "results": results,
    }, indent=2),
    encoding="utf-8",
)

print(f"Results cache: {path}")