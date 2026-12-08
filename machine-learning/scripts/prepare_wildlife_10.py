from pathlib import Path
from collections import Counter
import shutil
import math

# ==========================================
# CONFIGURATION
# ==========================================

ROOT = Path(__file__).resolve().parents[1]

SOURCE = ROOT / "datasets/wildlife_17_yolo"
TARGET = ROOT / "datasets/wildlife_10_yolo"

SPLITS = ["train", "val", "test"]

IMAGE_EXTENSIONS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".bmp",
    ".webp",
}

CLASS_MAPPING = {
    0: 0,    # BlackBear
    1: 1,    # WildBoar
    2: 2,    # SikaDeer
    3: 3,    # RoeDeer
    5: 4,    # RedFox
    7: 5,    # RaccoonDog
    8: 6,    # Dog
    12: 7,   # MuskDeer
    13: 8,   # Hare
    14: 9,   # Weasel
}

CLASS_NAMES = {
    0: "BlackBear",
    1: "WildBoar",
    2: "SikaDeer",
    3: "RoeDeer",
    4: "RedFox",
    5: "RaccoonDog",
    6: "Dog",
    7: "MuskDeer",
    8: "Hare",
    9: "Weasel",
}

EXPECTED_IMAGES = {
    "train": 13076,
    "val": 1629,
    "test": 1667,
}

# ==========================================
# SAFETY CHECKS
# ==========================================

if not SOURCE.is_dir():
    raise SystemExit(f"Source not found: {SOURCE}")

if TARGET.exists():
    raise SystemExit(
        f"Target already exists: {TARGET}\n"
        "Aborting to prevent accidental overwriting."
    )

# ==========================================
# VALIDATE ANNOTATIONS
# ==========================================

def read_annotations(label_path):

    annotations = []

    for line_number, line in enumerate(
        label_path.read_text().splitlines(), start=1
    ):

        if not line.strip():
            continue

        parts = line.split()

        if len(parts) != 5:
            raise ValueError(
                f"{label_path}:{line_number}: Invalid format"
            )

        class_id = int(parts[0])

        if not 0 <= class_id < 17:
            raise ValueError(
                f"{label_path}:{line_number}: Invalid class ID"
            )

        x, y, w, h = map(float, parts[1:])

        if not all(math.isfinite(v) for v in (x, y, w, h)):
            raise ValueError(
                f"{label_path}:{line_number}: Non-finite coordinate"
            )

        if not (
            0 <= x <= 1
            and 0 <= y <= 1
            and 0 < w <= 1
            and 0 < h <= 1
        ):
            raise ValueError(
                f"{label_path}:{line_number}: Invalid coordinates"
            )

        # Check bounding box boundaries.
        # Small tolerance accommodates rounding.
        tolerance = 0.00001

        if (
            x - w / 2 < -tolerance
            or y - h / 2 < -tolerance
            or x + w / 2 > 1 + tolerance
            or y + h / 2 > 1 + tolerance
        ):
            raise ValueError(
                f"{label_path}:{line_number}: Box outside image"
            )

        annotations.append((class_id, parts[1:]))

    return annotations


# ==========================================
# PHASE A: PREFLIGHT VALIDATION
# ==========================================

print("=== PREFLIGHT VALIDATION ===")

plans = {}
total_objects = Counter()

for split in SPLITS:

    image_dir = SOURCE / "images" / split
    label_dir = SOURCE / "labels" / split

    image_index = {}

    for image_path in sorted(image_dir.iterdir()):

        if (
            not image_path.is_file()
            or image_path.suffix.lower() not in IMAGE_EXTENSIONS
        ):
            continue

        if image_path.stem in image_index:
            raise ValueError(
                f"Duplicate image stem: {image_path.stem}"
            )

        image_index[image_path.stem] = image_path

    label_files = sorted(label_dir.glob("*.txt"))

    label_stems = {p.stem for p in label_files}

    if set(image_index) != label_stems:
        raise ValueError(
            f"Image-label pairing mismatch in {split}"
        )

    selected = []

    for label_path in label_files:

        annotations = read_annotations(label_path)

        if not annotations:
            continue

        classes = {a[0] for a in annotations}

        # Skip images containing only excluded classes.
        if classes.isdisjoint(CLASS_MAPPING):
            continue

        # Abort if unexpected mixed classes are found.
        if not classes.issubset(CLASS_MAPPING):
            raise ValueError(
                f"Unexpected mixed classes: {label_path}"
            )

        new_lines = []

        for old_id, coordinates in annotations:

            new_id = CLASS_MAPPING[old_id]

            new_line = " ".join(
                [str(new_id)] + coordinates
            )

            new_lines.append(new_line)

            total_objects[new_id] += 1

        selected.append(
            (
                image_index[label_path.stem],
                label_path.name,
                new_lines,
            )
        )

    if len(selected) != EXPECTED_IMAGES[split]:
        raise ValueError(
            f"{split}: Expected {EXPECTED_IMAGES[split]} "
            f"images, found {len(selected)}"
        )

    plans[split] = selected

    print(
        f"{split}: {len(selected)} selected images"
    )

if sum(total_objects.values()) != 17255:
    raise ValueError("Unexpected total bounding box count")

print("\nPreflight validation passed.")

# ==========================================
# PHASE B: CREATE NEW DATASET
# ==========================================

print("\n=== DATASET EXTRACTION ===")

for split in SPLITS:

    target_images = TARGET / "images" / split
    target_labels = TARGET / "labels" / split

    target_images.mkdir(parents=True)
    target_labels.mkdir(parents=True)

    for image_path, label_name, new_lines in plans[split]:

        # Copy original image.
        shutil.copy2(
            image_path,
            target_images / image_path.name
        )

        # Write remapped annotations.
        output_label = target_labels / label_name

        output_label.write_text(
            "\n".join(new_lines) + "\n"
        )

    print(f"{split}: {len(plans[split])} images copied")

# ==========================================
# PHASE C: GENERATE DATA.YAML
# ==========================================

yaml_lines = [
    f"path: {TARGET}",
    "train: images/train",
    "val: images/val",
    "test: images/test",
    "",
    f"nc: {len(CLASS_NAMES)}",
    "",
    "names:",
]

for class_id, class_name in CLASS_NAMES.items():
    yaml_lines.append(f"  {class_id}: {class_name}")

(TARGET / "data.yaml").write_text(
    "\n".join(yaml_lines) + "\n"
)

# ==========================================
# FINAL REPORT
# ==========================================

print("\n=== FINAL DATASET SUMMARY ===")

for split in SPLITS:
    print(f"{split}: {len(plans[split])} images")

print("\nCLASS DISTRIBUTION")

for class_id, name in CLASS_NAMES.items():
    print(f"{name:<15}: {total_objects[class_id]}")

print(
    "\nTotal images:",
    sum(len(p) for p in plans.values())
)

print(
    "Total bounding boxes:",
    sum(total_objects.values())
)

print("\nDataset location:", TARGET)

print("\nDataset preparation completed successfully.")
print("Original dataset remains unchanged.")
