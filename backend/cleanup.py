#!/usr/bin/env python3

import argparse
from datetime import datetime, timezone, timedelta
from pathlib import Path

from database import connect


def parse_timestamp(value):
    if not value:
        return None

    try:
        timestamp = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )

        if timestamp.tzinfo is None:
            return None

        return timestamp.astimezone(timezone.utc)

    except ValueError:
        return None


def main():
    parser = argparse.ArgumentParser(
        description="Wildlife image retention dry-run"
    )

    parser.add_argument(
        "--original-days",
        type=int,
        default=30
    )

    parser.add_argument(
        "--annotated-days",
        type=int,
        default=90
    )

    args = parser.parse_args()

    if args.original_days < 1 or args.annotated_days < 1:
        parser.error("Retention periods must be positive")

    now = datetime.now(timezone.utc)

    original_cutoff = now - timedelta(
        days=args.original_days
    )

    annotated_cutoff = now - timedelta(
        days=args.annotated_days
    )

    original_candidates = []
    annotated_candidates = []
    protected = 0
    skipped = 0

    with connect() as conn:

        rows = conn.execute("""
            SELECT
                i.image_id,
                i.camera_id,
                i.image_path,
                i.annotated_image_path,
                i.processed_at,
                i.status,
                EXISTS (
                    SELECT 1
                    FROM detections d
                    WHERE d.image_id = i.image_id
                      AND d.class_name = 'BlackBear'
                ) AS contains_bear
            FROM images i
        """).fetchall()

    base_dir = Path(__file__).resolve().parent

    uploads_root = (base_dir / "uploads").resolve()
    annotated_root = (base_dir / "results").resolve()

    def safe_path(value, root):
        if not value:
            return None

        path = Path(value)

        # Refuse symbolic links.
        if path.is_symlink():
            return None

        resolved = path.resolve()

        if not resolved.is_relative_to(root):
            return None

        if resolved.suffix.lower() not in {".jpg", ".jpeg"}:
            return None

        return resolved if resolved.is_file() else None

    for (
        image_id,
        camera_id,
        image_path,
        annotated_path,
        processed_at,
        status,
        contains_bear
    ) in rows:

        if status != "completed":
            skipped += 1
            continue

        if contains_bear:
            protected += 1
            continue

        timestamp = parse_timestamp(processed_at)

        if timestamp is None:
            skipped += 1
            continue

        original = safe_path(
            image_path,
            uploads_root
        )

        annotated = safe_path(
            annotated_path,
            annotated_root
        )

        if timestamp < original_cutoff and original:
            original_candidates.append(
                (image_id, camera_id, original)
            )

        if timestamp < annotated_cutoff and annotated:
            annotated_candidates.append(
                (image_id, camera_id, annotated)
            )

    print("\n=== WILDLIFE STORAGE CLEANUP ===")
    print("Mode: DRY RUN — no files will be deleted")
    print("Database images:", len(rows))
    print("Protected BlackBear images:", protected)
    print("Skipped records:", skipped)

    print("\nOriginal image candidates:",
          len(original_candidates))

    for image_id, camera_id, path in original_candidates:
        print(f"  {camera_id} | {image_id} | {path}")

    print("\nAnnotated image candidates:",
          len(annotated_candidates))

    for image_id, camera_id, path in annotated_candidates:
        print(f"  {camera_id} | {image_id} | {path}")

    print("\nDry run complete. No files changed.")


if __name__ == "__main__":
    main()
