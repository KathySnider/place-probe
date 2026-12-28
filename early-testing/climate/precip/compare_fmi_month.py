from test_fmi_annual import (
    CACHE,
    STATIONS,
    get_observations,
    get_grid,
    days_in_year,
)

YEAR = 1995
dates = days_in_year(YEAR)[:31]


def fmt(value):
    return f"{value:.2f}" if value is not None else "N/A"


for name, station in STATIONS.items():
    print(f"\n{name}")

    obs_path = CACHE / f"obs_{station}_{YEAR}.xml"

    if not obs_path.exists():
        print("Observation cache missing")
        continue

    observed, (lat, lon) = get_observations(station, YEAR)

    grid_path = CACHE / (
        f"grid_{station}_{YEAR}_RRday_{lat}_{lon}.json"
    )

    if not grid_path.exists():
        print("Grid cache missing")
        continue

    grid = get_grid(station, YEAR, "RRday", lat, lon)
    obs = observed["rrday"]

    print(f"{'Date':12} {'Observed (mm)':>15} {'FMI grid (mm)':>15}")

    for day in dates:
        print(
            f"{day:12} "
            f"{fmt(obs.get(day)):>15} "
            f"{fmt(grid.get(day)):>15}"
        )