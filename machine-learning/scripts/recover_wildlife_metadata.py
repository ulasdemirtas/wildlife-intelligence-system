from pathlib import Path
from collections import defaultdict, Counter
import hashlib
import csv

# ==========================================
# CONFIGURATION
# ==========================================

ROOT = Path(__file__).resolve().parents[1]

DATASET = ROOT / "datasets/wildlife_10_yolo"

SOURCES = {
    "day": ROOT / "images/voc_day/JPEGImages",
    "night": ROOT / "images/voc_night/JPEGImages",
}

OUTPUT = DATASET / "metadata.csv"

SPLITS = ["train", "val", "test"]

EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".bmp", ".webp"
}

# ==========================================
# HASH FUNCTION
# ==========================================

def file_hash(path):

    digest = hashlib.sha256()

    with path.open("rb") as file:

        while chunk := file.read(1024 * 1024):
            digest.update(chunk)

    return digest.hexdigest()


# ==========================================
# SAFETY CHECKS
# ==========================================

for period, directory in SOURCES.items():

    if not directory.is_dir():
        raise SystemExit(
            f"Source directory missing: {directory}"
        )

if not DATASET.is_dir():
    raise SystemExit("Target dataset missing")

if OUTPUT.exists():
    raise SystemExit(
        f"Metadata already exists: {OUTPUT}"
    )


# ==========================================
# PHASE A: INDEX ORIGINAL IMAGES
# ==========================================

source_index = defaultdict(list)

print("=== INDEXING ORIGINAL IMAGES ===")

for period, directory in SOURCES.items():

    images = sorted(
        p for p in directory.rglob("*")
        if p.is_file()
        and p.suffix.lower() in EXTENSIONS
    )

    print(f"\n{period.upper()}: {len(images)} images")

    for index, image_path in enumerate(images, 1):

        digest = file_hash(image_path)

        source_index[digest].append({
            "period": period,
            "path": str(image_path.relative_to(ROOT)),
        })

        if index % 5000 == 0:
            print(f"  Indexed {index}/{len(images)}")

print("\nUnique source hashes:", len(source_index))


# ==========================================
# PHASE B: MATCH GENERATED DATASET
# ==========================================

print("\n=== RECOVERING METADATA ===")

rows = []

total_counts = Counter()
class_period_counts = Counter()

for split in SPLITS:

    image_dir = DATASET / "images" / split
    label_dir = DATASET / "labels" / split

    images = sorted(
        p for p in image_dir.iterdir()
        if p.is_file()
        and p.suffix.lower() in EXTENSIONS
    )

    split_counts = Counter()

    for image_path in images:

        digest = file_hash(image_path)

        matches = source_index.get(digest, [])

        periods = {
            match["period"]
            for match in matches
        }

        if not matches:
            period = "unknown"

        elif len(periods) > 1:
            period = "ambiguous"

        else:
            period = next(iter(periods))

        label_path = (
            label_dir / f"{image_path.stem}.txt"
        )

        class_ids = {
            int(line.split()[0])
            for line in label_path.read_text().splitlines()
            if line.strip()
        }

        for class_id in class_ids:

            class_period_counts[
                (class_id, period)
            ] += 1

        rows.append({
            "filename": image_path.name,
            "split": split,
            "period": period,
            "class_ids": ";".join(
                str(c) for c in sorted(class_ids)
            ),
            "sha256": digest,
            "source_matches": len(matches),
            "original_paths": ";".join(
                match["path"] for match in matches
            ),
        })

        split_counts[period] += 1

    total_counts.update(split_counts)

    print(f"\n{split.upper()}")

    for period in [
        "day", "night", "ambiguous", "unknown"
    ]:
        print(f"  {period:<12}: {split_counts[period]}")


# ==========================================
# PHASE C: SAVE METADATA
# ==========================================

fields = [
    "filename",
    "split",
    "period",
    "class_ids",
    "sha256",
    "source_matches",
    "original_paths",
]

with OUTPUT.open("x", newline="") as file:

    writer = csv.DictWriter(
        file,
        fieldnames=fields
    )

    writer.writeheader()
    writer.writerows(rows)


# ==========================================
# FINAL REPORT
# ==========================================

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

print("\n" + "=" * 65)
print("FINAL LIGHTING DISTRIBUTION")
print("=" * 65)

for period in [
    "day", "night", "ambiguous", "unknown"
]:

    count = total_counts[period]

    percentage = (
        count / len(rows) * 100
        if rows else 0
    )

    print(
        f"{period:<12}: "
        f"{count:>6} ({percentage:.2f}%)"
    )

print("\nLIGHTING DISTRIBUTION BY CLASS")

print(
    f"{'Class':<15}"
    f"{'Day':>10}"
    f"{'Night':>10}"
    f"{'Ambiguous':>12}"
    f"{'Unknown':>10}"
)

for class_id, name in CLASS_NAMES.items():

    print(
        f"{name:<15}"
        f"{class_period_counts[class_id, 'day']:>10}"
        f"{class_period_counts[class_id, 'night']:>10}"
        f"{class_period_counts[class_id, 'ambiguous']:>12}"
        f"{class_period_counts[class_id, 'unknown']:>10}"
    )

print("\nTotal metadata records:", len(rows))
print("Metadata saved to:", OUTPUT)

print("\nMetadata recovery completed.")
print("No images or annotations modified.")
