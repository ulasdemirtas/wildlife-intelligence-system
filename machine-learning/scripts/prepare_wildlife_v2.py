#!/usr/bin/env python3

from pathlib import Path
from collections import Counter, defaultdict
import hashlib
import random
import shutil
import xml.etree.ElementTree as ET

import yaml
from PIL import Image


# ============================================================
# CONFIGURATION
# ============================================================

PROJECT = Path.home() / "projects/smart-bear-detector"

SOURCE = PROJECT / "images"

OUTPUT = PROJECT / "datasets/wildlife_17_yolo"

CLASSES = [
    "BlackBear",
    "WildBoar",
    "SikaDeer",
    "RoeDeer",
    "LeopardCat",
    "RedFox",
    "Leopard",
    "RaccoonDog",
    "Dog",
    "AmurTiger",
    "Badger",
    "Cow",
    "MuskDeer",
    "Hare",
    "Weasel",
    "Y.T.Marten",
    "Sable",
]

CLASS_IDS = {
    name.casefold().replace("_", "").replace(" ", "").replace(".", ""): i
    for i, name in enumerate(CLASSES)
}

TRAIN_RATIO = 0.80
VAL_RATIO = 0.10

SEED = 42

random.seed(SEED)


# ============================================================
# HELPERS
# ============================================================

def normalize_name(name):
    return (
        name.strip()
        .casefold()
        .replace("_", "")
        .replace(" ", "")
        .replace(".", "")
    )


def find_image(xml_path, image_dir, filename):
    """
    Find the image corresponding to an XML annotation.
    """

    candidates = []

    if filename:
        candidates.append(image_dir / Path(filename).name)

    for ext in (".jpg", ".jpeg", ".png", ".JPG", ".JPEG", ".PNG"):
        candidates.append(image_dir / f"{xml_path.stem}{ext}")

    for candidate in candidates:
        if candidate.is_file():
            return candidate

    return None


def convert_box(box, width, height):
    """
    Convert Pascal VOC bounding box to YOLO format.

    VOC:  xmin ymin xmax ymax
    YOLO: x_center y_center width height
    """

    xmin = float(box.findtext("xmin"))
    ymin = float(box.findtext("ymin"))
    xmax = float(box.findtext("xmax"))
    ymax = float(box.findtext("ymax"))

    xmin = max(0, min(xmin, width))
    xmax = max(0, min(xmax, width))

    ymin = max(0, min(ymin, height))
    ymax = max(0, min(ymax, height))

    if xmax <= xmin or ymax <= ymin:
        return None

    x_center = ((xmin + xmax) / 2) / width
    y_center = ((ymin + ymax) / 2) / height

    box_width = (xmax - xmin) / width
    box_height = (ymax - ymin) / height

    return x_center, y_center, box_width, box_height


def file_hash(path):
    """
    SHA256 hash used to identify exact duplicate images.
    """

    digest = hashlib.sha256()

    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)

    return digest.hexdigest()


# ============================================================
# DISCOVER DATA
# ============================================================

records = []
skipped = Counter()

for period in ("day", "night"):

    annotation_dir = SOURCE / f"voc_{period}" / "Annotations"
    image_dir = SOURCE / f"voc_{period}" / "JPEGImages"

    if not annotation_dir.is_dir():
        raise SystemExit(
            f"Missing annotation directory: {annotation_dir}"
        )

    if not image_dir.is_dir():
        raise SystemExit(
            f"Missing image directory: {image_dir}"
        )

    xml_files = sorted(annotation_dir.glob("*.xml"))

    print(f"\nScanning {period}: {len(xml_files)} annotations")

    for xml_path in xml_files:

        try:
            root = ET.parse(xml_path).getroot()
        except ET.ParseError:
            skipped["invalid_xml"] += 1
            continue

        filename = root.findtext("filename", "")

        image_path = find_image(
            xml_path,
            image_dir,
            filename
        )

        if image_path is None:
            skipped["missing_image"] += 1
            continue

        try:
            with Image.open(image_path) as image:
                width, height = image.size
                image.verify()
        except Exception:
            skipped["invalid_image"] += 1
            continue

        if width <= 0 or height <= 0:
            skipped["invalid_dimensions"] += 1
            continue

        labels = []

        unknown_class = False

        for obj in root.findall("object"):

            name = normalize_name(
                obj.findtext("name", "")
            )

            if name not in CLASS_IDS:
                unknown_class = True
                break

            box = obj.find("bndbox")

            if box is None:
                skipped["missing_box"] += 1
                unknown_class = True
                break

            try:
                converted = convert_box(
                    box,
                    width,
                    height
                )
            except (TypeError, ValueError):
                skipped["invalid_box"] += 1
                unknown_class = True
                break

            if converted is None:
                skipped["invalid_box"] += 1
                unknown_class = True
                break

            class_id = CLASS_IDS[name]

            labels.append(
                (class_id, *converted)
            )

        if unknown_class:
            skipped["invalid_or_unknown_annotation"] += 1
            continue

        if not labels:
            skipped["no_objects"] += 1
            continue

        records.append({
            "image": image_path,
            "labels": labels,
            "period": period,
            "hash": file_hash(image_path),
        })


print(f"\nUsable annotated records: {len(records)}")


# ============================================================
# GROUP EXACT DUPLICATES
# ============================================================

groups = defaultdict(list)

for record in records:
    groups[record["hash"]].append(record)

print(f"Unique image groups: {len(groups)}")


# ============================================================
# SPLIT DATASET
# ============================================================

group_keys = list(groups.keys())

random.shuffle(group_keys)

total_groups = len(group_keys)

train_end = int(total_groups * TRAIN_RATIO)

val_end = int(
    total_groups * (TRAIN_RATIO + VAL_RATIO)
)

split_keys = {
    "train": group_keys[:train_end],
    "val": group_keys[train_end:val_end],
    "test": group_keys[val_end:],
}


# ============================================================
# CREATE OUTPUT
# ============================================================

if OUTPUT.exists():
    raise SystemExit(
        f"Output already exists: {OUTPUT}\n"
        "Move or rename it before rebuilding."
    )

for split in ("train", "val", "test"):

    (OUTPUT / "images" / split).mkdir(
        parents=True,
        exist_ok=True
    )

    (OUTPUT / "labels" / split).mkdir(
        parents=True,
        exist_ok=True
    )


# ============================================================
# WRITE IMAGES AND LABELS
# ============================================================

statistics = {
    split: Counter()
    for split in ("train", "val", "test")
}

for split, keys in split_keys.items():

    for key in keys:

        # Use one record for each exact-duplicate group.
        # Duplicate records should be reviewed if their
        # annotations differ.
        group = groups[key]
        record = group[0]

        image_path = record["image"]

        name = key[:20]

        output_image = (
            OUTPUT / "images" / split /
            f"{name}{image_path.suffix.lower()}"
        )

        output_label = (
            OUTPUT / "labels" / split /
            f"{name}.txt"
        )

        shutil.copy2(
            image_path,
            output_image
        )

        with open(output_label, "w") as f:

            for label in record["labels"]:

                class_id, x, y, w, h = label

                f.write(
                    f"{class_id} "
                    f"{x:.6f} "
                    f"{y:.6f} "
                    f"{w:.6f} "
                    f"{h:.6f}\n"
                )

                statistics[split][
                    CLASSES[class_id]
                ] += 1


# ============================================================
# CREATE YOLO CONFIGURATION
# ============================================================

config = {
    "path": str(OUTPUT.resolve()),
    "train": "images/train",
    "val": "images/val",
    "test": "images/test",
    "nc": len(CLASSES),
    "names": {
        i: name
        for i, name in enumerate(CLASSES)
    }
}

with open(OUTPUT / "data.yaml", "w") as f:
    yaml.safe_dump(
        config,
        f,
        sort_keys=False
    )


# ============================================================
# REPORT
# ============================================================

print("\nDataset preparation completed.")

for split, keys in split_keys.items():

    print(
        f"\n{split.upper()}: "
        f"{len(keys)} unique images"
    )

    for animal in CLASSES:

        count = statistics[split][animal]

        print(
            f"  {animal:15s}: {count}"
        )

print("\nSkipped annotations:")

for reason, count in skipped.items():
    print(f"  {reason}: {count}")

print(f"\nDataset saved to: {OUTPUT}")
