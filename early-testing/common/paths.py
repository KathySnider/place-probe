from pathlib import Path

TEST_ROOT = Path(__file__).resolve().parents[1]

CACHE_ROOT = TEST_ROOT / "cache"
CLIMATE_ROOT = TEST_ROOT / "climate"

PRECIP_ROOT = CLIMATE_ROOT / "precip"
TEMPS_ROOT = CLIMATE_ROOT / "temps"

NGCD_CACHE = CACHE_ROOT / "ngcd"
FMI_CACHE = CACHE_ROOT / "fmi"
SMHI_STATION_CACHE = CACHE_ROOT / "smhi"
SMHI_GRID_CACHE = CACHE_ROOT / "smhi_grid"

CHELSA_CACHE = CACHE_ROOT / "chelsa"
FROST_CACHE = CACHE_ROOT / "frost"
SENORGE_CACHE = CACHE_ROOT / "senorge"
IMO_CACHE = CACHE_ROOT / "imo"

SMHI_DERIVED_CACHE = SMHI_STATION_CACHE / "derived"

GEOGRAPHY_ROOT = TEST_ROOT / "geography"
GHSL_CACHE = CACHE_ROOT / "ghsl"
OSM_CACHE = CACHE_ROOT / "osm"