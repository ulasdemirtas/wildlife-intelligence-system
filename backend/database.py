import json
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATABASE_PATH = BASE_DIR / "wildlife.db"


def connect():
    conn = sqlite3.connect(DATABASE_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


def initialize_database():

    with connect() as conn:

        conn.execute("""
            CREATE TABLE IF NOT EXISTS images (
                image_id TEXT PRIMARY KEY,
                camera_id TEXT NOT NULL,
                image_path TEXT,
                annotated_image_path TEXT,
                processed_at TEXT,
                status TEXT NOT NULL,
                detection_count INTEGER DEFAULT 0,
                model_version TEXT
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS detections (
                detection_id INTEGER PRIMARY KEY AUTOINCREMENT,
                image_id TEXT NOT NULL,
                class_id INTEGER NOT NULL,
                class_name TEXT NOT NULL,
                confidence REAL NOT NULL,
                x1 REAL,
                y1 REAL,
                x2 REAL,
                y2 REAL,
                FOREIGN KEY(image_id)
                    REFERENCES images(image_id)
                    ON DELETE CASCADE
            )
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_images_camera
            ON images(camera_id)
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_images_processed_at
            ON images(processed_at)
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_detections_class
            ON detections(class_name)
        """)


def save_result(result, model_version=None):

    image_id = result["image_id"]

    with connect() as conn:

        conn.execute("""
            INSERT INTO images (
                image_id,
                camera_id,
                image_path,
                annotated_image_path,
                processed_at,
                status,
                detection_count,
                model_version
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)

            ON CONFLICT(image_id) DO UPDATE SET
                camera_id = excluded.camera_id,
                image_path = excluded.image_path,
                annotated_image_path =
                    excluded.annotated_image_path,
                processed_at = excluded.processed_at,
                status = excluded.status,
                detection_count =
                    excluded.detection_count,
                model_version = COALESCE(
                    excluded.model_version,
                    images.model_version
                )
        """, (
            image_id,
            result["camera_id"],
            result.get("image_path"),
            result.get("annotated_image_path"),
            result.get("processed_at"),
            result["status"],
            result.get("detection_count", 0),
            model_version
        ))

        conn.execute(
            "DELETE FROM detections WHERE image_id = ?",
            (image_id,)
        )

        for detection in result.get("detections", []):

            bbox = detection["bbox_xyxy"]

            conn.execute("""
                INSERT INTO detections (
                    image_id,
                    class_id,
                    class_name,
                    confidence,
                    x1,
                    y1,
                    x2,
                    y2
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                image_id,
                detection["class_id"],
                detection["class_name"],
                detection["confidence"],
                *bbox
            ))


def import_existing_results(results_directory):

    imported = 0
    failed = 0

    for path in Path(results_directory).rglob("*.json"):

        try:
            result = json.loads(
                path.read_text(encoding="utf-8")
            )

            save_result(result)
            imported += 1

        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            sqlite3.Error
        ) as error:

            print(f"Import failed: {path}: {error}")
            failed += 1

    return imported, failed
