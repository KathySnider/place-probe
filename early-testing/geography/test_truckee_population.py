import json
import sys
from collections import deque
from pathlib import Path

import numpy as np
import rasterio
from rasterio.windows import Window, bounds, from_bounds
from pyproj import Transformer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.paths import GHSL_CACHE, OSM_CACHE
from common.us_test_places import BY_NAME

SMOD_URL = json.loads(
    (GHSL_CACHE / "us_test_smod_clusters_2020.json")
    .read_text(encoding="utf-8")
)["source"]

POP_URL = json.loads(
    (GHSL_CACHE / "us_test_population_centers_2020.json")
    .read_text(encoding="utf-8")
)["source"]

osm = json.loads(
    (OSM_CACHE / "us_test_place_nodes.json")
    .read_text(encoding="utf-8")
)

node = next(
    e for e in osm["elements"]
    if e["id"] == BY_NAME["Truckee"].osm_node_id
)

THRESHOLD = 0.5
RADIUS = 8


def label_components(mask):
    """Label eight-connected components."""

    labels = np.zeros(mask.shape, dtype=int)
    height, width = mask.shape
    count = 0

    for r, c in zip(*np.where(mask)):

        if labels[r, c]:
            continue

        count += 1
        labels[r, c] = count
        pending = deque([(r, c)])

        while pending:

            rr, cc = pending.popleft()

            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):

                    if dr == 0 and dc == 0:
                        continue

                    nr, nc = rr + dr, cc + dc

                    if not (
                        0 <= nr < height
                        and 0 <= nc < width
                    ):
                        continue

                    if mask[nr, nc] and not labels[nr, nc]:
                        labels[nr, nc] = count
                        pending.append((nr, nc))

    return labels, count


def touches_edge(mask):
    return bool(
        mask[0, :].any()
        or mask[-1, :].any()
        or mask[:, 0].any()
        or mask[:, -1].any()
    )


with rasterio.Env(
    GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
    CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
):
    with rasterio.open(SMOD_URL) as smod, \
         rasterio.open(POP_URL) as pop:

        if smod.crs != pop.crs:
            raise ValueError("CRS mismatch")

        transform = Transformer.from_crs(
            "EPSG:4326", smod.crs, always_xy=True
        )

        x, y = transform.transform(
            node["lon"], node["lat"]
        )

        row, col = smod.index(x, y)

        width = 2 * RADIUS + 1

        sw = Window(
            col - RADIUS, row - RADIUS,
            width, width,
        )

        classes = smod.read(1, window=sw)

        pw = from_bounds(
            *bounds(sw, smod.transform),
            transform=pop.transform,
        )

        raw = np.array([
            pw.col_off, pw.row_off,
            pw.width, pw.height,
        ])

        rounded = np.rint(raw)

        if not np.allclose(
            raw, rounded, atol=1e-6, rtol=0
        ):
            raise ValueError("Grid misalignment")

        pw = Window(*map(int, rounded))

        data = pop.read(1, window=pw, masked=True)
        values = data.data.astype(float)

        valid = (
            ~np.ma.getmaskarray(data)
            & np.isfinite(values)
            & (values >= 0)
        )

        populated = valid & (values >= THRESHOLD)

        labels, count = label_components(populated)

        # Label urban SMOD clusters separately.
        urban = np.isin(classes, [21, 22, 23, 30])
        urban_labels, urban_count = label_components(urban)

        fine_urban = np.repeat(
            np.repeat(urban_labels, 10, axis=0),
            10, axis=1,
        )

        if fine_urban.shape != data.shape:
            raise ValueError("Shape mismatch")

        # Locate OSM's town center in the 100 m raster.
        pr, pc = pop.index(x, y)

        r = int(pr - pw.row_off)
        c = int(pc - pw.col_off)

        seed_label = labels[r, c]

        print("Truckee")
        print(f"OSM center: {node['lat']}, {node['lon']}")
        print(f"Seed population cell: {data[r, c]}")
        print(f"Seed component: {seed_label}")
        print(f"Population components: {count}")
        print(f"Urban SMOD components: {urban_count}")
        print(f"Missing population cells: {(~valid).sum()}")

        print("\nUrban SMOD component labels:")
        print(urban_labels)

        affine = pop.window_transform(pw)

        candidates = []

        for component in range(1, count + 1):

            mask = labels == component
            rows, cols = np.where(mask)

            xs, ys = affine * (cols + 0.5, rows + 0.5)

            distance = np.hypot(xs - x, ys - y).min()

            overlaps = np.unique(fine_urban[mask])
            overlaps = overlaps[overlaps > 0].tolist()

            candidates.append({
                "id": component,
                "distance": float(distance),
                "population": float(values[mask].sum()),
                "cells": int(mask.sum()),
                "urban_clusters": overlaps,
                "edge": touches_edge(mask),
            })

        candidates.sort(key=lambda a: a["distance"])

        print("\nTen nearest population components:")

        for a in candidates[:10]:

            seed = " [OSM seed]" if a["id"] == seed_label else ""

            print(
                f"  Component {a['id']}{seed}: "
                f"distance={a['distance']:.1f} m, "
                f"population={a['population']:.1f}, "
                f"cells={a['cells']}, "
                f"urban={a['urban_clusters']}, "
                f"edge={a['edge']}"
            )

        print("\nSettlement association:")

        if seed_label == 0:
            sys.exit("No populated seed component")

        seed_mask = labels == seed_label

        overlaps = np.unique(fine_urban[seed_mask])
        overlaps = overlaps[overlaps > 0]

        if len(overlaps) != 1:
            sys.exit("No unique urban cluster association")

        urban_id = int(overlaps[0])

        urban_mask = fine_urban == urban_id

        if touches_edge(urban_mask):
            sys.exit("Urban cluster touches edge: expand radius")

        if touches_edge(seed_mask):
            sys.exit("Seed component touches edge: expand radius")

        fine_classes = np.repeat(
            np.repeat(classes, 10, axis=0),
            10, axis=1,
        )

        if np.any(seed_mask & (fine_classes == 13)):
            sys.exit("Seed also intersects a rural cluster")

        combined = urban_mask | seed_mask

        to_latlon = Transformer.from_crs(
            pop.crs, "EPSG:4326", always_xy=True
        )

        print(
            f"Associated SMOD cells: "
            f"{np.count_nonzero(urban_labels == urban_id)}"
        )

        print(
            f"Additional populated cells: "
            f"{np.count_nonzero(seed_mask & ~urban_mask)}"
        )

        for description, mask in [
            ("Seed component only", seed_mask),
            ("Urban cluster only", urban_mask),
            ("Combined settlement", combined),
        ]:

            included = mask & valid & (values > 0)

            rows, cols = np.where(included)
            weights = values[included]

            xs, ys = affine * (cols + 0.5, rows + 0.5)

            cx = np.average(xs, weights=weights)
            cy = np.average(ys, weights=weights)

            lon, lat = to_latlon.transform(cx, cy)

            print(f"\n{description}")
            print(f"  Population: {weights.sum():,.1f}")
            print(f"  Center: {lat:.6f}, {lon:.6f}")
            print(
                f"  Missing cells: "
                f"{np.count_nonzero(mask & ~valid)}"
            )

        path = GHSL_CACHE / "us_test_population_centers_2020.json"

        payload = json.loads(path.read_text(encoding="utf-8"))

        # The final iteration above is the combined footprint.
        payload["centers"]["Truckee"] = {
            "latitude": float(lat),
            "longitude": float(lon),
            "population": float(weights.sum()),
            "populated_cells": len(weights),
            "missing_cells": int(
                np.count_nonzero(combined & ~valid)
            ),
            "method": "urban_cluster_plus_seed_component",
            "provisional": True,
        }

        path.write_text(
            json.dumps(payload, indent=2),
            encoding="utf-8",
        )

        print(f"\nUpdated cache: {path}")   
                 