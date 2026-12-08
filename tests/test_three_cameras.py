import concurrent.futures
import json
import time
import urllib.request
from pathlib import Path

BASE_URL = "http://192.168.4.24:8000"

CAMERAS = [
    "camera_01",
    "camera_02",
    "camera_03",
]

IMAGE = Path(
    "datasets/black_bear_combined/images/"
    "day_dayBlackBearbunight1234_514ea5c2ba.jpg"
)

API_KEY = (
    Path.home() / ".wildlife_api_key"
).read_text().strip()

IMAGE_DATA = IMAGE.read_bytes()


def test_camera(camera_id):
    start = time.perf_counter()

    upload_request = urllib.request.Request(
        f"{BASE_URL}/api/v1/cameras/{camera_id}/images",
        data=IMAGE_DATA,
        headers={
            "X-API-Key": API_KEY,
            "Content-Type": "image/jpeg",
        },
        method="POST",
    )

    with urllib.request.urlopen(
        upload_request, timeout=30
    ) as response:
        upload = json.load(response)

    image_id = upload["image_id"]

    upload_time = time.perf_counter() - start

    result_url = (
        f"{BASE_URL}/api/v1/cameras/"
        f"{camera_id}/images/{image_id}/result"
    )

    deadline = time.monotonic() + 120

    while time.monotonic() < deadline:
        result_request = urllib.request.Request(
            result_url,
            headers={"X-API-Key": API_KEY},
        )

        with urllib.request.urlopen(
            result_request, timeout=10
        ) as response:
            result = json.load(response)

        if result.get("status") == "completed":
            return {
                "camera": camera_id,
                "upload_seconds": round(upload_time, 3),
                "total_seconds": round(
                    time.perf_counter() - start, 3
                ),
                "detections": result.get("detection_count"),
                "status": "completed",
                "image_id": image_id,
            }

        if result.get("status") == "failed":
            raise RuntimeError(
                f"Inference failed for {camera_id}"
            )

        time.sleep(0.25)

    raise TimeoutError(f"Timeout for {camera_id}")


print("=== THREE-CAMERA LOAD TEST ===")

start = time.perf_counter()

with concurrent.futures.ThreadPoolExecutor(
    max_workers=3
) as executor:

    futures = {
        executor.submit(test_camera, camera): camera
        for camera in CAMERAS
    }

    results = []

    for future in concurrent.futures.as_completed(futures):
        camera = futures[future]

        try:
            result = future.result()
            results.append(result)

            print(
                f"{camera}: "
                f"{result['total_seconds']}s, "
                f"{result['detections']} detections"
            )

        except Exception as exc:
            print(f"{camera}: FAILED - {exc}")

elapsed = time.perf_counter() - start

print("\n=== SUMMARY ===")
print("Successful cameras:", len(results))
print("Total elapsed:", round(elapsed, 3), "seconds")
