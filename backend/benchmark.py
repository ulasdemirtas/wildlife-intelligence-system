from ultralytics import YOLO
from pathlib import Path
import time
import statistics

MODEL_PATH = Path.home() / "wildlife-server/models/best_ncnn_model"
IMAGE_DIR = Path.home() / "wildlife-server/uploads/camera_01"

images = sorted(IMAGE_DIR.glob("*.jpg"))

if not images:
    raise RuntimeError("No JPEG images found")

model = YOLO(str(MODEL_PATH), task="detect")

# Warm-up
print("Warming up...")
for _ in range(5):
    model.predict(
        source=str(images[0]),
        imgsz=640,
        device="cpu",
        verbose=False
    )

# Benchmark
print("Starting benchmark...")

times = []

for i in range(50):
    image = images[i % len(images)]

    start = time.perf_counter()

    model.predict(
        source=str(image),
        imgsz=640,
        device="cpu",
        verbose=False
    )

    elapsed = time.perf_counter() - start
    times.append(elapsed)

print("\n===== Raspberry Pi NCNN Benchmark =====")
print(f"Iterations: {len(times)}")
print(f"Average: {statistics.mean(times)*1000:.1f} ms")
print(f"Median: {statistics.median(times)*1000:.1f} ms")
print(f"Minimum: {min(times)*1000:.1f} ms")
print(f"Maximum: {max(times)*1000:.1f} ms")
print(f"Throughput: {len(times)/sum(times):.2f} images/sec")
