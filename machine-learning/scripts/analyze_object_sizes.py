from pathlib import Path
from collections import Counter, defaultdict
import csv
import statistics
import yaml

ROOT = Path(__file__).resolve().parent.parent
DATASET = ROOT / "datasets/wildlife_10_yolo"
OUTPUT = ROOT / "results/evaluation/object_sizes"

OUTPUT.mkdir(parents=True, exist_ok=True)

with (DATASET / "data.yaml").open() as file:
    config = yaml.safe_load(file)

names = config["names"]

categories = [
    "tiny",
    "small",
    "medium",
    "large",
    "very_large",
]

def classify_area(area):
    if area < 0.0025:
        return "tiny"
    if area < 0.01:
        return "small"
    if area < 0.05:
        return "medium"
    if area < 0.20:
        return "large"
    return "very_large"


metadata = {}

with (DATASET / "metadata.csv").open(newline="") as file:
    for row in csv.DictReader(file):
        key = (
            row["split"],
            Path(row["filename"]).stem
        )
        metadata[key] = row["period"]


records = []

split_counts = defaultdict(Counter)
class_counts = defaultdict(Counter)
lighting_counts = defaultdict(Counter)

class_areas = defaultdict(list)

print("=== ANALYZING BOUNDING BOX SIZES ===")

for split in ["train", "val", "test"]:

    labels = sorted(
        (DATASET / "labels" / split).glob("*.txt")
    )

    for label_path in labels:

        period = metadata.get(
            (split, label_path.stem),
            "unknown"
        )

        for line in label_path.read_text().splitlines():

            if not line.strip():
                continue

            class_id, cx, cy, width, height = line.split()

            class_id = int(class_id)
            width = float(width)
            height = float(height)

            area = width * height
            category = classify_area(area)
            class_name = names[class_id]

            split_counts[split][category] += 1
            class_counts[class_name][category] += 1
            lighting_counts[period][category] += 1

            class_areas[class_name].append(area)

            records.append({
                "filename": label_path.stem,
                "split": split,
                "period": period,
                "class_id": class_id,
                "class_name": class_name,
                "width": width,
                "height": height,
                "relative_area": area,
                "area_percent": area * 100,
                "size_category": category,
            })

    print(f"{split}: {len(labels)} label files processed")


def print_table(title, counts):

    print(f"\n=== {title} ===")

    print(
        f"{'Group':<20}"
        + "".join(f"{c:>12}" for c in categories)
        + f"{'Total':>12}"
    )

    for group, values in counts.items():

        print(
            f"{group:<20}"
            + "".join(
                f"{values[c]:>12}"
                for c in categories
            )
            + f"{sum(values.values()):>12}"
        )


print_table("SIZE DISTRIBUTION BY SPLIT", split_counts)
print_table("SIZE DISTRIBUTION BY CLASS", class_counts)
print_table("SIZE DISTRIBUTION BY LIGHTING", lighting_counts)


print("\n=== RELATIVE AREA STATISTICS ===")

print(
    f"{'Class':<20}"
    f"{'Min %':>12}"
    f"{'Median %':>12}"
    f"{'Mean %':>12}"
    f"{'Max %':>12}"
)

for class_name, areas in class_areas.items():

    print(
        f"{class_name:<20}"
        f"{min(areas)*100:>12.3f}"
        f"{statistics.median(areas)*100:>12.3f}"
        f"{statistics.mean(areas)*100:>12.3f}"
        f"{max(areas)*100:>12.3f}"
    )


bear_test = defaultdict(Counter)

for record in records:

    if (
        record["class_name"] == "BlackBear"
        and record["split"] == "test"
    ):

        bear_test[record["period"]][
            record["size_category"]
        ] += 1


print_table(
    "BLACKBEAR TEST SIZE DISTRIBUTION",
    bear_test
)


print("\n=== FINAL VALIDATION ===")

print(f"Total bounding boxes: {len(records)}")

if len(records) != 17255:
    raise ValueError(
        f"Expected 17255 boxes, found {len(records)}"
    )

output_file = OUTPUT / "object_sizes.csv"

with output_file.open("w", newline="") as file:

    writer = csv.DictWriter(
        file,
        fieldnames=list(records[0].keys())
    )

    writer.writeheader()
    writer.writerows(records)

print(f"CSV saved to: {output_file}")

print("\nObject size analysis completed.")
print("No original images or annotations modified.")
