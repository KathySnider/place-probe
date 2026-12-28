import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from common.paths import FMI_CACHE

import requests
import xml.etree.ElementTree as ET
from collections import defaultdict

URL = "https://opendata.fmi.fi/wfs"

params = {
    "service": "WFS",
    "version": "2.0.0",
    "request": "getFeature",
    "storedquery_id": (
        "fmi::observations::weather::daily::simple"
    ),
#    "place": "Sodankyla",
    "fmisid": "101932",
    "starttime": "1995-01-01T00:00:00Z",
    "endtime": "1995-01-07T23:59:59Z"
}

print("Fetching Finnish observations...", flush=True)

response = requests.get(
    URL,
    params=params,
    timeout=60
)

print(f"HTTP status: {response.status_code}")
if not response.ok:
    print(response.text)

response.raise_for_status()

with open(FMI_CACHE / "fmi_sample.xml", "wb") as f:
    f.write(response.content)

root = ET.fromstring(response.content)

observations = defaultdict(list)

for element in root.findall(".//{*}BsWfsElement"):
    name = element.findtext("{*}ParameterName")
    value = element.findtext("{*}ParameterValue")
    timestamp = element.findtext("{*}Time")

    if name:
        observations[name].append((timestamp, value))

print(f"Parameters returned: {len(observations)}")

for name, records in sorted(observations.items()):
    print(f"\n{name}")

    for timestamp, value in records:
        print(f"  {timestamp}: {value}")

if not observations:
    print(response.text[:3000])