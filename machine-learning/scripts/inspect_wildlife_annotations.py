from pathlib import Path
from collections import defaultdict
import csv
import random
import cv2
import numpy as np
import yaml

# ==========================================
# CONFIGURATION
# ==========================================

ROOT = Path(__file__).resolve().parents[1]

DATASET = ROOT / "datasets/wildlife_10_yolo"

OUTPUT = ROOT / "results/wildlife_10_inspection"

SPLIT = "train"

SAMPLES_PER_PERIOD = 5

TILE_WIDTH = 480
TILE_HEIGHT = 320
HEADER_HEIGHT = 50

random.seed(42)

OUTPUT.mkdir(parents=True, exist_ok=True)

# ==========================================
# LOAD CLASS CONFIGURATION
# ==========================================

config = yaml.safe_load(
    (DATASET / "data.yaml").read_text()
)

CLASSES = config["names"]

# ==========================================
# LOAD METADATA
# ==========================================

groups = defaultdict(list)

with (DATASET / "metadata.csv").open() as file:

    reader = csv.DictReader(file)

    for row in reader:

        if row["split"] != SPLIT:
            continue

        period = row["period"]

        if period not in {"day", "night"}:
            continue

        class_ids = [
            int(value)
            for value in row["class_ids"].split(";")
            if value
        ]

        for class_id in class_ids:

            groups[(class_id, period)].append(row)


# ==========================================
# DRAW GROUND-TRUTH BOUNDING BOXES
# ==========================================

def annotate_image(row):

    image_path = (
        DATASET / "images" /
        row["split"] / row["filename"]
    )

    label_path = (
        DATASET / "labels" /
        row["split"] /
        f"{image_path.stem}.txt"
    )

    image = cv2.imread(str(image_path))

    if image is None:
        raise ValueError(
            f"Cannot read image: {image_path}"
        )

    height, width = image.shape[:2]

    # Read YOLO annotations
    for line in label_path.read_text().splitlines():

        if not line.strip():
            continue

        parts = line.split()

        class_id = int(parts[0])

        x, y, w, h = map(float, parts[1:])

        # Convert normalized coordinates
        # into original pixel coordinates

        x1 = round((x - w / 2) * width)
        y1 = round((y - h / 2) * height)

        x2 = round((x + w / 2) * width)
        y2 = round((y + h / 2) * height)

        # Keep coordinates inside image boundaries
        x1 = max(0, min(x1, width - 1))
        y1 = max(0, min(y1, height - 1))
        x2 = max(0, min(x2, width - 1))
        y2 = max(0, min(y2, height - 1))

        # Draw bounding box
        cv2.rectangle(
            image,
            (x1, y1),
            (x2, y2),
            (0, 255, 0),
            3
        )

        # Draw class name
        cv2.putText(
            image,
            CLASSES[class_id],
            (x1, max(25, y1 - 10)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (0, 255, 0),
            2
        )

    return image


# ==========================================
# RESIZE WITHOUT DISTORTION
# ==========================================

def create_tile(row):

    image = annotate_image(row)

    height, width = image.shape[:2]

    available_height = TILE_HEIGHT - HEADER_HEIGHT

    scale = min(
        TILE_WIDTH / width,
        available_height / height
    )

    new_width = max(1, round(width * scale))
    new_height = max(1, round(height * scale))

    resized = cv2.resize(
        image,
        (new_width, new_height),
        interpolation=cv2.INTER_AREA
    )

    tile = np.zeros(
        (TILE_HEIGHT, TILE_WIDTH, 3),
        dtype=np.uint8
    )

    offset_x = (TILE_WIDTH - new_width) // 2

    offset_y = HEADER_HEIGHT + (
        available_height - new_height
    ) // 2

    tile[
        offset_y:offset_y + new_height,
        offset_x:offset_x + new_width
    ] = resized

    # Add lighting and filename information
    cv2.putText(
        tile,
        row["period"].upper(),
        (10, 18),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.5,
        (255, 255, 255),
        1
    )

    cv2.putText(
        tile,
        row["filename"],
        (10, 39),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.45,
        (200, 200, 200),
        1
    )

    return tile


# ==========================================
# GENERATE CONTACT SHEETS
# ==========================================

print("=== VISUAL ANNOTATION INSPECTION ===")

total_samples = 0

for class_id, class_name in CLASSES.items():

    tiles = []

    print(f"\n{class_name}")

    for period in ("day", "night"):

        candidates = groups[(class_id, period)]

        count = min(
            SAMPLES_PER_PERIOD,
            len(candidates)
        )

        selected = random.sample(
            candidates,
            count
        )

        print(
            f"  {period}: "
            f"{count} selected from "
            f"{len(candidates)} images"
        )

        for row in selected:

            tiles.append(create_tile(row))

            total_samples += 1

        # Preserve contact sheet layout if
        # insufficient images are available
        for _ in range(SAMPLES_PER_PERIOD - count):

            tiles.append(
                np.zeros(
                    (TILE_HEIGHT, TILE_WIDTH, 3),
                    dtype=np.uint8
                )
            )

    # First row: daytime images
    day_row = np.hstack(
        tiles[:SAMPLES_PER_PERIOD]
    )

    # Second row: nighttime images
    night_row = np.hstack(
        tiles[SAMPLES_PER_PERIOD:]
    )

    contact_sheet = np.vstack(
        [day_row, night_row]
    )

    output_path = OUTPUT / (
        f"{class_id:02d}_{class_name}.jpg"
    )

    success = cv2.imwrite(
        str(output_path),
        contact_sheet,
        [cv2.IMWRITE_JPEG_QUALITY, 95]
    )

    if not success:
        raise OSError(
            f"Cannot save: {output_path}"
        )

    print(f"  Saved: {output_path.name}")


print("\n=== INSPECTION SUMMARY ===")

print("Classes:", len(CLASSES))
print("Total sampled images:", total_samples)
print("Output directory:", OUTPUT)

print("\nVisual inspection sheets generated.")
print("Original dataset remains unchanged.")
