from pathlib import Path
from collections import Counter, defaultdict
from PIL import Image
import hashlib
import math
import yaml

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "datasets/wildlife_10_yolo"

SPLITS = ["train", "val", "test"]

EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".bmp", ".webp"
}

config = yaml.safe_load(
    (DATASET / "data.yaml").read_text()
)

CLASSES = config["names"]
NC = config["nc"]

errors = []
warnings = []

total_images = 0
total_objects = 0

class_counts = Counter()
image_hashes = defaultdict(list)

print("=== DATASET VALIDATION ===")
print("Dataset:", DATASET)
print("Classes:", NC)

if NC != 10 or set(CLASSES) != set(range(NC)):
    raise SystemExit("Invalid class configuration")

# ==========================================
# VALIDATE EACH DATASET SPLIT
# ==========================================

for split in SPLITS:

    print(f"\n=== {split.upper()} ===")

    image_dir = DATASET / "images" / split
    label_dir = DATASET / "labels" / split

    images = sorted(
        p for p in image_dir.iterdir()
        if p.is_file()
        and p.suffix.lower() in EXTENSIONS
    )

    labels = sorted(label_dir.glob("*.txt"))

    image_stems = {p.stem for p in images}
    label_stems = {p.stem for p in labels}

    missing_labels = image_stems - label_stems
    missing_images = label_stems - image_stems

    if len(image_stems) != len(images):
        errors.append(f"{split}: Duplicate image stems")

    for stem in missing_labels:
        errors.append(f"{split}: Missing label: {stem}")

    for stem in missing_images:
        errors.append(f"{split}: Missing image: {stem}")

    split_objects = 0
    split_classes = Counter()
    lighting = Counter()
    resolutions = Counter()

    # ======================================
    # IMAGE VALIDATION
    # ======================================

    for index, image_path in enumerate(images, start=1):

        try:
            with Image.open(image_path) as img:

                resolutions[img.size] += 1

                # Decode image to detect corruption
                img.load()

            # Calculate SHA-256 fingerprint
            digest = hashlib.sha256(
                image_path.read_bytes()
            ).hexdigest()

            image_hashes[digest].append(
                (split, image_path.name)
            )

        except Exception as exc:
            errors.append(
                f"Invalid image: {image_path}: {exc}"
            )

        # Day/night classification from filename
        name = image_path.name.lower()

        if name.startswith("day_"):
            lighting["day"] += 1

        elif name.startswith("night_"):
            lighting["night"] += 1

        else:
            lighting["unknown"] += 1

        if index % 2000 == 0:
            print(
                f"Validated {index}/{len(images)} images"
            )

    # ======================================
    # ANNOTATION VALIDATION
    # ======================================

    for label_path in labels:

        seen = set()

        lines = [
            line.strip()
            for line in label_path.read_text().splitlines()
            if line.strip()
        ]

        if not lines:
            warnings.append(
                f"Empty annotation: {label_path}"
            )

        for line_number, line in enumerate(lines, 1):

            try:
                parts = line.split()

                if len(parts) != 5:
                    raise ValueError("Invalid format")

                class_id = int(parts[0])

                if not 0 <= class_id < NC:
                    raise ValueError("Invalid class ID")

                x, y, w, h = map(float, parts[1:])

                if not all(
                    math.isfinite(v)
                    for v in (x, y, w, h)
                ):
                    raise ValueError(
                        "Non-finite coordinates"
                    )

                if not (
                    0 <= x <= 1
                    and 0 <= y <= 1
                    and 0 < w <= 1
                    and 0 < h <= 1
                ):
                    raise ValueError(
                        "Invalid normalized coordinates"
                    )

                tolerance = 0.00001

                if (
                    x - w / 2 < -tolerance
                    or y - h / 2 < -tolerance
                    or x + w / 2 > 1 + tolerance
                    or y + h / 2 > 1 + tolerance
                ):
                    raise ValueError(
                        "Bounding box outside image"
                    )

                annotation = (class_id, x, y, w, h)

                if annotation in seen:
                    warnings.append(
                        f"Duplicate annotation: {label_path}"
                    )

                seen.add(annotation)

                split_classes[class_id] += 1
                split_objects += 1

            except ValueError as exc:

                errors.append(
                    f"{label_path}:{line_number}: {exc}"
                )

    total_images += len(images)
    total_objects += split_objects

    class_counts.update(split_classes)

    print("\nImages:", len(images))
    print("Labels:", len(labels))
    print("Bounding boxes:", split_objects)

    print("\nLighting distribution:")

    for name, count in lighting.items():
        print(f"  {name}: {count}")

    print("\nImage resolutions:")

    for resolution, count in resolutions.most_common(5):
        print(f"  {resolution}: {count}")

    print("\nClass distribution:")

    for class_id in range(NC):
        print(
            f"  {CLASSES[class_id]:<15}"
            f"{split_classes[class_id]}"
        )

# ==========================================
# CHECK DATA LEAKAGE
# ==========================================

cross_split_duplicates = []
within_split_duplicates = []

for digest, records in image_hashes.items():

    if len(records) < 2:
        continue

    splits = {record[0] for record in records}

    if len(splits) > 1:
        cross_split_duplicates.append(records)

    else:
        within_split_duplicates.append(records)

# ==========================================
# FINAL REPORT
# ==========================================

print("\n" + "=" * 60)
print("FINAL VALIDATION REPORT")
print("=" * 60)

print("Total images:", total_images)
print("Total bounding boxes:", total_objects)

print("Unique image hashes:", len(image_hashes))

print(
    "Cross-split duplicate groups:",
    len(cross_split_duplicates)
)

print(
    "Within-split duplicate groups:",
    len(within_split_duplicates)
)

print("Errors:", len(errors))
print("Warnings:", len(warnings))

print("\nTOTAL CLASS DISTRIBUTION")

for class_id in range(NC):
    print(
        f"{CLASSES[class_id]:<15}"
        f"{class_counts[class_id]}"
    )

if errors:

    print("\nFIRST 20 ERRORS")

    for error in errors[:20]:
        print(error)

if warnings:

    print("\nFIRST 20 WARNINGS")

    for warning in warnings[:20]:
        print(warning)

if cross_split_duplicates:

    print("\nFIRST 10 CROSS-SPLIT DUPLICATE GROUPS")

    for records in cross_split_duplicates[:10]:
        print(records)

if errors or cross_split_duplicates:
    print("\nVALIDATION FAILED — INVESTIGATION REQUIRED")
    raise SystemExit(1)

elif warnings or within_split_duplicates:
    print("\nVALIDATION PASSED WITH WARNINGS")

else:
    print("\nVALIDATION PASSED")

print("No dataset files modified.")
