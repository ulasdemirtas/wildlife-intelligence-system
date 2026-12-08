from pathlib import Path
from collections import Counter

# Source dataset
SOURCE = Path("datasets/wildlife_17_yolo")

# Original class mapping
CLASSES = {
    0: "BlackBear",
    1: "WildBoar",
    2: "SikaDeer",
    3: "RoeDeer",
    4: "LeopardCat",
    5: "RedFox",
    6: "Leopard",
    7: "RaccoonDog",
    8: "Dog",
    9: "AmurTiger",
    10: "Badger",
    11: "Cow",
    12: "MuskDeer",
    13: "Hare",
    14: "Weasel",
    15: "Y.T.Marten",
    16: "Sable",
}

# Classes selected for the new model
KEEP = {0, 1, 2, 3, 5, 7, 8, 12, 13, 14}

SPLITS = ["train", "val", "test"]

total_objects = Counter()
total_images = Counter()
total_categories = Counter()

for split in SPLITS:

    label_dir = SOURCE / "labels" / split

    object_counts = Counter()
    image_counts = Counter()
    categories = Counter()

    label_files = sorted(label_dir.glob("*.txt"))

    print(f"\n{'=' * 65}")
    print(f"DATASET SPLIT: {split.upper()}")
    print(f"{'=' * 65}")

    for label_file in label_files:

        image_classes = set()
        image_objects = Counter()

        try:
            for line in label_file.read_text().splitlines():

                if not line.strip():
                    continue

                parts = line.split()

                if len(parts) != 5:
                    raise ValueError("Invalid annotation format")

                class_id = int(parts[0])

                if class_id not in CLASSES:
                    raise ValueError("Unknown class ID")

                image_objects[class_id] += 1
                image_classes.add(class_id)

        except (ValueError, OSError) as exc:

            categories["invalid"] += 1
            print(f"Invalid: {label_file.name}: {exc}")
            continue

        object_counts.update(image_objects)
        image_counts.update(image_classes)

        if not image_classes:
            categories["empty"] += 1

        elif image_classes.issubset(KEEP):
            categories["selected_only"] += 1

        elif image_classes.isdisjoint(KEEP):
            categories["excluded_only"] += 1

        else:
            categories["mixed"] += 1

    print(f"\nTotal label files: {len(label_files)}")

    print("\nCLASS DISTRIBUTION")
    print(f"{'Class':<18}{'Objects':>10}{'Images':>10}{'Action':>12}")

    for class_id, name in CLASSES.items():

        action = "KEEP" if class_id in KEEP else "EXCLUDE"

        print(
            f"{name:<18}"
            f"{object_counts[class_id]:>10}"
            f"{image_counts[class_id]:>10}"
            f"{action:>12}"
        )

    print("\nIMAGE CATEGORIES")

    for category in [
        "selected_only",
        "excluded_only",
        "mixed",
        "empty",
        "invalid",
    ]:
        print(f"{category:<20}: {categories[category]}")

    total_objects.update(object_counts)
    total_images.update(image_counts)
    total_categories.update(categories)


print(f"\n{'=' * 65}")
print("FINAL DATASET SUMMARY")
print(f"{'=' * 65}")

print("\nSELECTED CLASSES")

for class_id in sorted(KEEP):

    print(
        f"{CLASSES[class_id]:<18}"
        f"Objects: {total_objects[class_id]:>6}"
        f" | Images: {total_images[class_id]:>6}"
    )

print("\nTOTAL IMAGE CATEGORIES")

for category, count in sorted(total_categories.items()):
    print(f"{category:<20}: {count}")

print(
    "\nTotal selected objects:",
    sum(total_objects[c] for c in KEEP)
)

print(
    "Total analyzed label files:",
    sum(total_categories.values())
)

print("\nAnalysis completed. No dataset files modified.")
