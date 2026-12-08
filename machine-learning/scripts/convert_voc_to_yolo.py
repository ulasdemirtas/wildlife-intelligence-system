#!/usr/bin/env python3

"""
Convert Pascal VOC black bear annotations to YOLO format.

Input structure:
    datasets/black_bear_combined/
        images/
            day_BlackBear1.jpg
            night_BlackBear2.jpg
        annotations/
            day_BlackBear1.xml
            night_BlackBear2.xml

Output structure:
    datasets/black_bear_yolo/
        images/
            train/
            val/
            test/
        labels/
            train/
            val/
            test/
        data.yaml

Features:
    - Matches images using XML file basename.
    - Ignores outdated <filename> values inside XML.
    - Extracts only BlackBear objects.
    - Converts Pascal VOC boxes to YOLO format.
    - Preserves day/night proportions.
    - Splits data into 70% train, 20% validation, 10% test.
    - Keeps original files unchanged.
"""

import argparse
import random
import shutil
import xml.etree.ElementTree as ET

from pathlib import Path
from collections import defaultdict


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

TRAIN_RATIO = 0.70
VAL_RATIO = 0.20
TEST_RATIO = 0.10

CLASS_ID = 0
CLASS_NAME = "black_bear"

IMAGE_EXTENSIONS = [
    ".jpg",
    ".jpeg",
    ".png",
    ".JPG",
    ".JPEG",
    ".PNG",
]


# --------------------------------------------------
# FIND MATCHING IMAGE
# --------------------------------------------------

def find_image(images_dir, xml_file):
    """
    Match XML and image using the XML filename stem.

    Example:
        XML:
            night_nightBlackBear123.xml

        Image:
            night_nightBlackBear123.jpg

    We intentionally ignore the <filename> tag
    inside the XML.
    """

    image_stem = xml_file.stem

    for extension in IMAGE_EXTENSIONS:

        candidate = images_dir / f"{image_stem}{extension}"

        if candidate.is_file():
            return candidate

    return None


# --------------------------------------------------
# CONVERT VOC BOUNDING BOX TO YOLO
# --------------------------------------------------

def voc_to_yolo(xmin, ymin, xmax, ymax, width, height):

    # Clamp coordinates to image boundaries.
    xmin = max(0.0, min(float(xmin), width))
    xmax = max(0.0, min(float(xmax), width))

    ymin = max(0.0, min(float(ymin), height))
    ymax = max(0.0, min(float(ymax), height))

    if xmax <= xmin or ymax <= ymin:
        return None

    x_center = ((xmin + xmax) / 2.0) / width
    y_center = ((ymin + ymax) / 2.0) / height

    box_width = (xmax - xmin) / width
    box_height = (ymax - ymin) / height

    return (
        x_center,
        y_center,
        box_width,
        box_height,
    )


# --------------------------------------------------
# PARSE XML ANNOTATION
# --------------------------------------------------

def parse_annotation(xml_file):

    tree = ET.parse(xml_file)
    root = tree.getroot()

    size = root.find("size")

    if size is None:
        raise ValueError("Missing <size> element")

    width = int(float(size.findtext("width", "0")))
    height = int(float(size.findtext("height", "0")))

    if width <= 0 or height <= 0:
        raise ValueError("Invalid image dimensions")

    labels = []

    for obj in root.findall("object"):

        name = obj.findtext("name", "")

        # Normalize variations such as:
        # BlackBear, blackbear, black_bear, Black Bear
        normalized_name = (
            name.lower()
            .replace("_", "")
            .replace(" ", "")
            .replace("-", "")
        )

        if normalized_name != "blackbear":
            continue

        bbox = obj.find("bndbox")

        if bbox is None:
            continue

        try:

            xmin = float(bbox.findtext("xmin"))
            ymin = float(bbox.findtext("ymin"))
            xmax = float(bbox.findtext("xmax"))
            ymax = float(bbox.findtext("ymax"))

        except (TypeError, ValueError):
            continue

        converted = voc_to_yolo(
            xmin,
            ymin,
            xmax,
            ymax,
            width,
            height,
        )

        if converted is None:
            continue

        x, y, w, h = converted

        labels.append(
            f"{CLASS_ID} "
            f"{x:.6f} "
            f"{y:.6f} "
            f"{w:.6f} "
            f"{h:.6f}"
        )

    return labels


# --------------------------------------------------
# DETERMINE DAY OR NIGHT
# --------------------------------------------------

def determine_period(filename):

    name = filename.lower()

    if name.startswith("day_"):
        return "day"

    if name.startswith("night_"):
        return "night"

    return "unknown"


# --------------------------------------------------
# COLLECT VALID DATASET ENTRIES
# --------------------------------------------------

def collect_dataset(source):

    images_dir = source / "images"
    annotations_dir = source / "annotations"

    if not images_dir.is_dir():
        raise FileNotFoundError(
            f"Images directory not found: {images_dir}"
        )

    if not annotations_dir.is_dir():
        raise FileNotFoundError(
            f"Annotations directory not found: {annotations_dir}"
        )

    groups = defaultdict(list)

    skipped_missing_image = 0
    skipped_no_bear = 0
    skipped_invalid_xml = 0

    xml_files = sorted(annotations_dir.glob("*.xml"))

    print(f"\nFound {len(xml_files)} XML annotations.")

    for xml_file in xml_files:

        image_file = find_image(images_dir, xml_file)

        if image_file is None:

            print(
                f"SKIP {xml_file.name}: "
                "Matching image not found"
            )

            skipped_missing_image += 1
            continue

        try:

            labels = parse_annotation(xml_file)

        except (ET.ParseError, ValueError, TypeError) as error:

            print(
                f"SKIP {xml_file.name}: "
                f"Invalid annotation: {error}"
            )

            skipped_invalid_xml += 1
            continue

        if not labels:

            print(
                f"SKIP {xml_file.name}: "
                "No valid BlackBear bounding boxes"
            )

            skipped_no_bear += 1
            continue

        period = determine_period(xml_file.name)

        groups[period].append(
            {
                "image": image_file,
                "xml": xml_file,
                "labels": labels,
            }
        )

    print("\nDataset inspection:")
    print("----------------------------")

    total_valid = 0

    for period in sorted(groups):

        count = len(groups[period])

        print(f"{period}: {count} valid images")

        total_valid += count

    print(f"\nTotal valid images: {total_valid}")

    print("\nSkipped:")
    print(f"Missing images: {skipped_missing_image}")
    print(f"No valid bear boxes: {skipped_no_bear}")
    print(f"Invalid XML: {skipped_invalid_xml}")

    return groups


# --------------------------------------------------
# SPLIT DATASET
# --------------------------------------------------

def split_dataset(groups, seed):

    rng = random.Random(seed)

    splits = {
        "train": [],
        "val": [],
        "test": [],
    }

    for period, entries in groups.items():

        entries = entries.copy()

        rng.shuffle(entries)

        total = len(entries)

        train_count = int(total * TRAIN_RATIO)
        val_count = int(total * VAL_RATIO)

        train_end = train_count
        val_end = train_count + val_count

        splits["train"].extend(
            entries[:train_end]
        )

        splits["val"].extend(
            entries[train_end:val_end]
        )

        splits["test"].extend(
            entries[val_end:]
        )

        print(
            f"\n{period.upper()} split:"
            f"\n  Train: {train_count}"
            f"\n  Val:   {val_count}"
            f"\n  Test:  {total - val_end}"
        )

    return splits


# --------------------------------------------------
# CREATE OUTPUT DIRECTORIES
# --------------------------------------------------

def create_directories(output):

    for split in ["train", "val", "test"]:

        (output / "images" / split).mkdir(
            parents=True,
            exist_ok=True,
        )

        (output / "labels" / split).mkdir(
            parents=True,
            exist_ok=True,
        )


# --------------------------------------------------
# WRITE YOLO DATASET
# --------------------------------------------------

def write_dataset(splits, output):

    total_written = 0

    for split, entries in splits.items():

        print(
            f"\nWriting {split}: "
            f"{len(entries)} images"
        )

        for entry in entries:

            source_image = entry["image"]

            destination_image = (
                output
                / "images"
                / split
                / source_image.name
            )

            destination_label = (
                output
                / "labels"
                / split
                / f"{source_image.stem}.txt"
            )

            shutil.copy2(
                source_image,
                destination_image,
            )

            destination_label.write_text(
                "\n".join(entry["labels"]) + "\n",
                encoding="utf-8",
            )

            total_written += 1

    return total_written


# --------------------------------------------------
# CREATE DATA.YAML
# --------------------------------------------------

def create_yaml(output):

    yaml_file = output / "data.yaml"

    # Absolute path prevents errors when training
    # from a different working directory.
    dataset_path = output.resolve().as_posix()

    yaml_content = f"""# Black Bear Detection Dataset
# Pascal VOC converted to YOLO

path: "{dataset_path}"

train: images/train
val: images/val
test: images/test

nc: 1

names:
  0: black_bear
"""

    yaml_file.write_text(
        yaml_content,
        encoding="utf-8",
    )

    return yaml_file


# --------------------------------------------------
# MAIN
# --------------------------------------------------

def main():

    parser = argparse.ArgumentParser(
        description=(
            "Convert BlackBear Pascal VOC annotations "
            "to YOLO detection format."
        )
    )

    parser.add_argument(
        "source",
        type=Path,
        help="Source dataset directory",
    )

    parser.add_argument(
        "output",
        type=Path,
        help="Output YOLO dataset directory",
    )

    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Random seed for reproducible splits",
    )

    args = parser.parse_args()

    source = args.source.expanduser().resolve()
    output = args.output.expanduser().resolve()

    print("\n================================")
    print(" BLACK BEAR VOC -> YOLO CONVERTER")
    print("================================")

    print(f"\nSource: {source}")
    print(f"Output: {output}")

    if source == output:
        parser.error(
            "Source and output directories must differ."
        )

    if source in output.parents or output in source.parents:
        parser.error(
            "Source and output directories must not be nested."
        )

    groups = collect_dataset(source)

    total_valid = sum(
        len(entries)
        for entries in groups.values()
    )

    if total_valid == 0:

        parser.error(
            "No valid black bear annotations found."
        )

    # Avoid mixing results with files from previous runs.
    if output.exists() and any(output.iterdir()):

        parser.error(
            f"Output directory is not empty: {output}\n"
            "Choose a new output directory or rename "
            "the existing directory before retrying."
        )

    splits = split_dataset(
        groups,
        args.seed,
    )

    create_directories(output)

    written = write_dataset(
        splits,
        output,
    )

    yaml_file = create_yaml(output)

    print("\n================================")
    print(" CONVERSION COMPLETE")
    print("================================")

    print(f"\nImages converted: {written}")
    print(f"YOLO configuration: {yaml_file}")

    print("\nDataset distribution:")

    for split, entries in splits.items():

        print(
            f"  {split}: {len(entries)}"
        )

    print("\nClass mapping:")
    print("  0 = black_bear")

    print("\nReady for YOLO training!")


if __name__ == "__main__":
    main()
