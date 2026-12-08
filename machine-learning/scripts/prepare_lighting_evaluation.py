from pathlib import Path
from collections import Counter
import csv
import yaml

ROOT = Path(__file__).resolve().parent.parent

DATASET = ROOT / "datasets/wildlife_10_yolo"
METADATA = DATASET / "metadata.csv"
OUTPUT = ROOT / "results/evaluation/lighting_configs"

EXPECTED = {
    "day": 946,
    "night": 721,
}

OUTPUT.mkdir(parents=True, exist_ok=True)

with (DATASET / "data.yaml").open() as file:
    original_config = yaml.safe_load(file)

groups = {
    "day": [],
    "night": [],
}

class_counts = {
    "day": Counter(),
    "night": Counter(),
}

seen = set()

print("=== READING TEST METADATA ===")

with METADATA.open(newline="") as file:

    reader = csv.DictReader(file)

    for row in reader:

        if row["split"].strip() != "test":
            continue

        period = row["period"].strip().lower()

        if period not in groups:
            raise ValueError(
                f"Unexpected lighting period: {period}"
            )

        filename = row["filename"].strip()

        image_path = (
            DATASET / "images/test" / filename
        ).resolve()

        label_path = (
            DATASET / "labels/test"
            / f"{image_path.stem}.txt"
        )

        if not image_path.is_file():
            raise FileNotFoundError(image_path)

        if not label_path.is_file():
            raise FileNotFoundError(label_path)

        if image_path in seen:
            raise ValueError(
                f"Duplicate image: {image_path}"
            )

        seen.add(image_path)
        groups[period].append(image_path)

        with label_path.open() as labels:

            for line in labels:

                if not line.strip():
                    continue

                class_id = int(line.split()[0])

                class_counts[period][class_id] += 1


print("\n=== PREFLIGHT VALIDATION ===")

for period, expected in EXPECTED.items():

    actual = len(groups[period])

    print(f"{period}: {actual} images")

    if actual != expected:
        raise ValueError(
            f"{period}: expected {expected}, got {actual}"
        )

if len(seen) != 1667:
    raise ValueError("Unexpected total test image count")

total_boxes = sum(
    sum(counts.values())
    for counts in class_counts.values()
)

if total_boxes != 1763:
    raise ValueError(
        f"Expected 1763 bounding boxes, got {total_boxes}"
    )

print("Preflight validation passed.")


print("\n=== GENERATING CONFIGURATIONS ===")

for period, images in groups.items():

    manifest = OUTPUT / f"test_{period}.txt"

    manifest.write_text(
        "\n".join(str(path) for path in sorted(images))
        + "\n"
    )

    config = original_config.copy()

    config["path"] = str(DATASET)
    config["test"] = str(manifest.resolve())

    config_path = OUTPUT / f"data_{period}.yaml"

    with config_path.open("w") as file:

        yaml.safe_dump(
            config,
            file,
            sort_keys=False
        )

    print(f"\n{period.upper()}")
    print(f"Images: {len(images)}")
    print(f"Manifest: {manifest}")
    print(f"Configuration: {config_path}")


print("\n=== CLASS DISTRIBUTION ===")

print(
    f"{'Class':<20}"
    f"{'Day':>10}"
    f"{'Night':>10}"
    f"{'Total':>10}"
)

names = original_config["names"]

for class_id in range(original_config["nc"]):

    name = names[class_id]

    day = class_counts["day"][class_id]
    night = class_counts["night"][class_id]

    print(
        f"{name:<20}"
        f"{day:>10}"
        f"{night:>10}"
        f"{day + night:>10}"
    )

day_total = sum(class_counts["day"].values())
night_total = sum(class_counts["night"].values())

print(
    f"{'TOTAL':<20}"
    f"{day_total:>10}"
    f"{night_total:>10}"
    f"{day_total + night_total:>10}"
)

print("\nLighting evaluation preparation completed.")
print("No original images or annotations modified.")
