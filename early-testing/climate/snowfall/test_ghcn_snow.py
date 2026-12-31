import requests
import calendar
import statistics
from collections import defaultdict

url = "https://www.ncei.noaa.gov/pub/data/ghcn/daily/all/"

stations = {
    "Revelstoke Airport Rd": "CAN01176751",
    "Revelstoke additional": "CAN01176754",
}

for name, station_id in stations.items():
    print(f"\n{name}", flush=True)

    response = requests.get(
        f"{url}{station_id}.dly", timeout=120
    )
    response.raise_for_status()

    annual = defaultdict(list)

    for line in response.text.splitlines():
        if line[17:21] != "SNOW":
            continue

        year = int(line[11:15])
        month = int(line[15:17])

        if not 1981 <= year <= 2010:
            continue

        days = calendar.monthrange(year, month)[1]

        for day in range(days):
            pos = 21 + day * 8

            value = int(line[pos:pos + 5])
            qflag = line[pos + 6]

            if value >= 0 and qflag == " ":
                annual[year].append(value)

    complete = {}

    for year in range(1981, 2011):
        values = annual[year]
        expected = 365 + calendar.isleap(year)
        inches = sum(values) / 25.4

        print(
            f"{year}: {len(values)}/{expected} days, "
            f"{inches:.2f} inches"
        )

        if len(values) == expected:
            complete[year] = inches

    print(f"Complete years: {len(complete)}/30")

    if complete:
        print("Years used:", list(complete))
        print(
            f"Average annual snowfall: "
            f"{statistics.mean(complete.values()):.2f} in/year"
        )