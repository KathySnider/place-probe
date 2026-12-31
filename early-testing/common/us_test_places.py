from dataclasses import dataclass


@dataclass(frozen=True)
class TestPlace:
    name: str
    state: str
    geoid: str
    census_lat: float
    census_lon: float
    census_population: int
    picker_elevation_ft: float
    picker_anchor_lat: float
    picker_anchor_lon: float
    osm_node_id: int


PLACES = [
    TestPlace(
        "Flagstaff", "Arizona", "0423620",
        35.185212, -111.620698, 76445, 6833.8,
        35.185212, -111.620698, 2131573925,
    ),
    TestPlace(
        "Truckee", "California", "0680588",
        39.350548, -120.193943, 17066, 6654.8,
        39.350548, -120.193943, 141037345,
    ),
    TestPlace(
        "Telluride", "Colorado", "0876795",
        37.940233, -107.818152, 2160, 8751.5,
        37.937494, -107.812285, 151945795,
    ),
    TestPlace(
        "Marquette", "Michigan", "2651900",
        46.550698, -87.395833, 21325, 696.4,
        46.543491, -87.396433, 153528543,
    ),
    TestPlace(
        "Duluth", "Minnesota", "2717000",
        46.774458, -92.134135, 87093, 972.8,
        46.781594, -92.158367, 19188464,
    ),
    TestPlace(
        "Fargo", "North Dakota", "3825700",
        46.864700, -96.829080, 131627, 901.2,
        46.864700, -96.829080, 151568544,
    ),
    TestPlace(
        "Bend", "Oregon", "4105800",
        44.056683, -121.307991, 103390, 3637.0,
        44.058173, -121.315310, 150949235,
    ),
    TestPlace(
        "Leavenworth", "Washington", "5338845",
        47.594704, -120.663913, 2569, 1170.1,
        47.596914, -120.661081, 150977117,
    ),
    TestPlace(
        "Roslyn", "Washington", "5360055",
        47.270030, -121.141205, 1076, 4472.9,
        47.270030, -121.141205, 48658972,
    ),
]

BY_NAME = {p.name: p for p in PLACES}
BY_GEOID = {p.geoid: p for p in PLACES}