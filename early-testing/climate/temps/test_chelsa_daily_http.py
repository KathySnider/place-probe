import requests
import time

url = (
    "https://zhc-c.s3.cloud.switch.ch/"
    "chelsadailytasmax/chelsa/global/daily/tasmax/"
    "2010/CHELSA_tasmax_01_01_2010_V.2.1.tif"
)

start = time.perf_counter()

try:
    with requests.get(
        url,
        headers={"Range": "bytes=0-1023"},
        stream=True,
        timeout=120,
    ) as response:

        print("Status:", response.status_code)
        print("Content-Type:", response.headers.get("Content-Type"))
        print("Content-Length:", response.headers.get("Content-Length"))
        print("Content-Range:", response.headers.get("Content-Range"))
        print("Accept-Ranges:", response.headers.get("Accept-Ranges"))
        print("First bytes:", response.raw.read(16))
        print("Elapsed:", time.perf_counter() - start)

except requests.exceptions.RequestException as e:
    print(e)