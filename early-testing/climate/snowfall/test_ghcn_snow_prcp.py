import calendar
import requests

base_url = "https://www.ncei.noaa.gov/pub/data/ghcn/daily/all"

stations = {
    "Stampede Pass":         ("USW00024237", 1984),
    "Flagstaff Airport":     ("USW00003103", 1984),
    "Revelstoke Airport Rd": ("CAN01176751", 1990),
}

divisors = {
    "PRCP": 254.0,
    "SNOW": 25.4,
}

for name, (station_id, test_year) in stations.items():
    print(f"\n{name} - {test_year}", flush=True)

    url = f"{base_url}/{station_id}.dly"

    response = requests.get(url, timeout=120)
    response.raise_for_status()

    monthly = {
        month: {
            element: {"total": 0.0, "valid": 0}
            for element in divisors
        }
        for month in range(1, 13)
    }

    for line in response.text.splitlines():

        year = int(line[11:15])
        month = int(line[15:17])
        element = line[17:21]

        if year != test_year:
            continue

        if element not in divisors:
            continue

        days = calendar.monthrange(year, month)[1]

        for day in range(days):
            pos = 21 + day * 8

            value = int(line[pos:pos + 5])
            qflag = line[pos + 6]

            if value == -9999 or qflag != " ":
                continue

            monthly[month][element]["total"] += (
                value / divisors[element]
            )
            monthly[month][element]["valid"] += 1

    print(
        f"{'Month':<8}"
        f"{'PRCP (in)':>12}"
        f"{'Valid days':>12}"
        f"{'SNOW (in)':>12}"
        f"{'Valid days':>12}"
    )

    annual_prcp = 0.0
    annual_snow = 0.0
    annual_prcp_days = 0
    annual_snow_days = 0
    annual_expected = 0

    for month in range(1, 13):
        days = calendar.monthrange(test_year, month)[1]

        prcp = monthly[month]["PRCP"]
        snow = monthly[month]["SNOW"]

        prcp_text = (
            f"{prcp['total']:.2f}"
            if prcp["valid"] else "NoData"
        )

        snow_text = (
            f"{snow['total']:.2f}"
            if snow["valid"] else "NoData"
        )

        print(
            f"{calendar.month_abbr[month]:<8}"
            f"{prcp_text:>12}"
            f"{prcp['valid']:>8}/{days:<3}"
            f"{snow_text:>12}"
            f"{snow['valid']:>8}/{days:<3}"
        )

        annual_prcp += prcp["total"]
        annual_snow += snow["total"]
        annual_prcp_days += prcp["valid"]
        annual_snow_days += snow["valid"]
        annual_expected += days

    print()
    print(f"Recorded annual precipitation: {annual_prcp:.2f} inches")
    print(f"Valid days: {annual_prcp_days}/{annual_expected}")

    print(f"Recorded annual snowfall: {annual_snow:.2f} inches")
    print(f"Valid days: {annual_snow_days}/{annual_expected}")