import requests

URL = (
    "https://opendata-download-metobs.smhi.se/"
    "api/version/latest.json"
)

response = requests.get(URL, timeout=60)
print(f"HTTP status: {response.status_code}")
response.raise_for_status()

resources = response.json()["resource"]

print(f"Total parameters: {len(resources)}\n")

for resource in resources:
    print(
        resource.get("key"),
        resource.get("title"),
        resource.get("summary", "")
    )