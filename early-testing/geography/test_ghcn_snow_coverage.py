import calendar
import sys
from pathlib import Path
from statistics import mean

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.paths import CACHE_ROOT

CACHE = CACHE_ROOT / "noaa"

STATIONS = {
    "USC00451504": "Cle Elum",
    "USC00452384": "Easton",
}

for station, name in STATIONS.items():

    print(f"\n{name}")

    records = {}

    for line in (CACHE / f"{station}.dly").read_text(
        encoding="ascii"
    ).splitlines():

        if line[17:21] != "SNOW":
            continue

        year = int(line[11:15])
        month = int(line[15:17])

        if not 1991 <= year <= 2020:
            continue

        days = calendar.monthrange(year, month)[1]

        for day in range(1, days + 1):

            offset = 21 + (day - 1) * 8

            value = int(line[offset:offset + 5])
            mflag = line[offset + 5]
            qflag = line[offset + 6]

            if value < 0 or qflag.strip() or mflag == "P":
                continue

            records[year, month, day] = value

    complete_years = []

    print(f"{'Year':6s} {'Valid days':>12s} {'Snowfall in':>12s}")

    for year in range(1991, 2021):

        values = [
            v for (y, m, d), v in records.items()
            if y == year
        ]

        expected = 366 if calendar.isleap(year) else 365

        total = sum(values) / 25.4

        complete = len(values) == expected

        if complete:
            complete_years.append(total)

        print(
            f"{year:<6d} "
            f"{len(values):3d}/{expected:<3d}     "
            f"{total:10.2f}"
            f"{'' if complete else ' (partial)'}"
        )

    print(f"\nComplete years: {len(complete_years)}/30")
    print(f"Accepted daily records: {len(records)}/10958")

    if complete_years:
        print(
            f"Mean of complete years: "
            f"{mean(complete_years):.2f} in/year"
        )

    print("\nCoverage by calendar month (2006-2012):")

    print(
        f"{'Month':>5s} {'Expected':>9s}"
        f" {'Valid':>7s} {'Zero':>7s}"
        f" {'Snow days':>10s} {'Coverage':>10s}"
    )

    for month in range(1, 13):

        expected = sum(
            calendar.monthrange(y, month)[1]
            for y in range(2006, 2013)
        )

        values = [
            v for (y, m, d), v in records.items()
            if 2006 <= y <= 2012 and m == month
        ]

        zeros = sum(v == 0 for v in values)
        snowy = sum(v > 0 for v in values)

        print(
            f"{month:5d} {expected:9d}"
            f" {len(values):7d} {zeros:7d}"
            f" {snowy:10d}"
            f" {100 * len(values) / expected:9.1f}%"
        )

        precip = {}

    for line in (CACHE / f"{station}.dly").read_text(
        encoding="ascii"
    ).splitlines():

        if line[17:21] != "PRCP":
            continue

        year = int(line[11:15])
        month = int(line[15:17])

        if not 2006 <= year <= 2012:
            continue

        for day in range(
            1, calendar.monthrange(year, month)[1] + 1
        ):
            offset = 21 + (day - 1) * 8

            value = int(line[offset:offset + 5])
            mflag = line[offset + 5]
            qflag = line[offset + 6]

            if value < 0 or qflag.strip() or mflag == "P":
                continue

            precip[year, month, day] = (value, mflag)

    print("\nPrecipitation on missing snowfall days:")

    print(
        f"{'Month':>5s} {'Missing':>9s}"
        f" {'Dry':>7s} {'Wet/trace':>10s}"
        f" {'Unknown':>9s}"
    )

    for month in range(1, 13):

        missing = dry = wet = unknown = 0

        for year in range(2006, 2013):

            for day in range(
                1, calendar.monthrange(year, month)[1] + 1
            ):

                key = (year, month, day)

                if key in records:
                    continue

                missing += 1

                if key not in precip:
                    unknown += 1

                elif precip[key] == (0, " ") or (
                    precip[key][0] == 0
                    and precip[key][1] != "T"
                ):
                    dry += 1

                else:
                    wet += 1

        print(
            f"{month:5d} {missing:9d}"
            f" {dry:7d} {wet:10d} {unknown:9d}"
        )

        tmin = {}

    for line in (CACHE / f"{station}.dly").read_text(
        encoding="ascii"
    ).splitlines():

        if line[17:21] != "TMIN":
            continue

        year = int(line[11:15])
        month = int(line[15:17])

        if not 2006 <= year <= 2012:
            continue

        for day in range(
            1, calendar.monthrange(year, month)[1] + 1
        ):
            offset = 21 + (day - 1) * 8

            value = int(line[offset:offset + 5])
            qflag = line[offset + 6]

            if value == -9999 or qflag.strip():
                continue

            tmin[year, month, day] = value / 10.0

    print("\nMissing snowfall on wet or unknown precip days:")

    print(
        f"{'Month':>5s} {'Tmin <= 0C':>11s}"
        f" {'0-5C':>7s} {'Above 5C':>9s}"
        f" {'Unknown':>9s}"
    )

    for month in range(1, 13):

        cold = marginal = warm = unknown = 0

        for year in range(2006, 2013):

            for day in range(
                1, calendar.monthrange(year, month)[1] + 1
            ):

                key = (year, month, day)

                if key in records:
                    continue

                if key in precip:
                    value, flag = precip[key]

                    if value == 0 and flag != "T":
                        continue

                if key not in tmin:
                    unknown += 1
                elif tmin[key] <= 0:
                    cold += 1
                elif tmin[key] <= 5:
                    marginal += 1
                else:
                    warm += 1

        print(
            f"{month:5d} {cold:11d}"
            f" {marginal:7d} {warm:9d}"
            f" {unknown:9d}"
        )