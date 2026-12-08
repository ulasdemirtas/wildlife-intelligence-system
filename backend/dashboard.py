import os
import hmac
import time
import shutil
import sqlite3

from pathlib import Path
from datetime import datetime, timezone
from contextlib import closing

from fastapi import APIRouter, HTTPException, Header, Query
from fastapi.responses import FileResponse


BASE_DIR = Path(__file__).resolve().parent
DATABASE = BASE_DIR / "wildlife.db"

CAMERAS = ["camera_01", "camera_02", "camera_03"]

router = APIRouter()

START_TIME = time.monotonic()


def authenticate(key):
    expected = os.environ.get("WILDLIFE_API_KEY")

    if not expected:
        raise HTTPException(503, "API key unavailable")

    if not key or not hmac.compare_digest(
        key.encode("utf-8"),
        expected.encode("utf-8")
    ):
        raise HTTPException(401, "Unauthorized")


def connect():
    conn = sqlite3.connect(
        DATABASE.as_uri() + "?mode=ro",
        uri=True,
        timeout=5
    )

    conn.row_factory = sqlite3.Row

    return conn


def system_resources():
    temperature = None
    memory = {}

    try:
        temperature = round(
            int(
                Path(
                    "/sys/class/thermal/thermal_zone0/temp"
                ).read_text()
            ) / 1000,
            1
        )
    except (OSError, ValueError):
        pass

    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            name, value = line.split(":", 1)
            memory[name] = int(value.strip().split()[0])
    except (OSError, ValueError):
        pass

    total = memory.get("MemTotal", 0)
    available = memory.get("MemAvailable", 0)

    disk = shutil.disk_usage(BASE_DIR)

    return {
        "temperature_c": temperature,
        "ram_total_mb": round(total / 1024),
        "ram_used_mb": round((total - available) / 1024),
        "ram_percent": round(
            (total - available) * 100 / total, 1
        ) if total else None,
        "disk_total_gb": round(disk.total / 2**30, 1),
        "disk_used_gb": round(disk.used / 2**30, 1),
        "disk_percent": round(
            disk.used * 100 / disk.total, 1
        ),
        "cpu_load_1min": os.getloadavg()[0],
        "uptime_seconds": int(
            time.monotonic() - START_TIME
        )
    }


@router.get("/dashboard")
def dashboard_page():
    return FileResponse(
        BASE_DIR / "web" / "index.html",
        media_type="text/html"
    )


@router.get("/api/dashboard/overview")
def overview(x_api_key: str = Header(default=None)):

    authenticate(x_api_key)

    with closing(connect()) as conn:

        totals = dict(conn.execute("""
            SELECT
                COUNT(*) AS images,
                SUM(CASE WHEN status = 'completed'
                    THEN 1 ELSE 0 END) AS completed,
                SUM(CASE WHEN status = 'failed'
                    THEN 1 ELSE 0 END) AS failed
            FROM images
        """).fetchone())

        totals["detections"] = conn.execute("""
            SELECT COUNT(*) FROM detections
        """).fetchone()[0]

        totals["bear_images"] = conn.execute("""
            SELECT COUNT(DISTINCT image_id)
            FROM detections
            WHERE class_name = 'BlackBear'
        """).fetchone()[0]

        classes = [
            dict(row) for row in conn.execute("""
                SELECT class_name, COUNT(*) AS count
                FROM detections
                GROUP BY class_name
                ORDER BY count DESC
            """)
        ]

        models = [
            dict(row) for row in conn.execute("""
                SELECT
                    COALESCE(
                        model_version, 'Unknown legacy'
                    ) AS model_version,
                    COUNT(*) AS count
                FROM images
                GROUP BY model_version
                ORDER BY count DESC
            """)
        ]

        cameras = []

        for camera_id in CAMERAS:

            row = dict(conn.execute("""
                SELECT
                    COUNT(*) AS images,
                    MAX(processed_at) AS last_activity
                FROM images
                WHERE camera_id = ?
            """, (camera_id,)).fetchone())

            row["camera_id"] = camera_id
            row["activity"] = "No recorded activity"

            if row["last_activity"]:

                try:
                    last = datetime.fromisoformat(
                        row["last_activity"].replace(
                            "Z", "+00:00"
                        )
                    )

                    if last.tzinfo is None:
                        last = last.replace(
                            tzinfo=timezone.utc
                        )

                    age = (
                        datetime.now(timezone.utc) - last
                    ).total_seconds()

                    row["activity"] = (
                        "Recently active"
                        if age < 120 else "Idle / unknown"
                    )

                except ValueError:
                    row["activity"] = "Unknown"

            cameras.append(row)

    return {
        "totals": totals,
        "classes": classes,
        "models": models,
        "cameras": cameras,
        "system": system_resources()
    }


@router.get("/api/dashboard/images")
def images(
    camera: str = "",
    animal: str = "",
    model: str = "",
    confidence: float = Query(0.0, ge=0, le=1),
    limit: int = Query(24, ge=1, le=100),
    offset: int = Query(0, ge=0),
    x_api_key: str = Header(default=None)
):

    authenticate(x_api_key)

    conditions = ["1=1"]
    params = []

    if camera:
        conditions.append("i.camera_id = ?")
        params.append(camera)

    if model:
        conditions.append("""
            COALESCE(i.model_version, 'Unknown legacy') = ?
        """)
        params.append(model)

    if animal or confidence > 0:

        clause = """
            EXISTS (
                SELECT 1 FROM detections d
                WHERE d.image_id = i.image_id
                AND d.confidence >= ?
        """

        params.append(confidence)

        if animal:
            clause += " AND d.class_name = ?"
            params.append(animal)

        conditions.append(clause + ")")

    where = " AND ".join(conditions)

    with closing(connect()) as conn:

        total = conn.execute(
            f"SELECT COUNT(*) FROM images i WHERE {where}",
            params
        ).fetchone()[0]

        rows = conn.execute(f"""
            SELECT
                i.image_id,
                i.camera_id,
                i.processed_at,
                i.status,
                i.detection_count,
                i.model_version
            FROM images i
            WHERE {where}
            ORDER BY i.processed_at DESC, i.image_id DESC
            LIMIT ? OFFSET ?
        """, params + [limit, offset]).fetchall()

        output = []

        for row in rows:

            item = dict(row)

            item["detections"] = [
                dict(d) for d in conn.execute("""
                    SELECT class_name, confidence
                    FROM detections
                    WHERE image_id = ?
                    ORDER BY confidence DESC
                """, (item["image_id"],))
            ]

            output.append(item)

    return {
        "total": total,
        "items": output
    }


@router.get("/api/dashboard/image/{image_id}/{kind}")
def image_file(
    image_id: str,
    kind: str,
    x_api_key: str = Header(default=None)
):

    authenticate(x_api_key)

    if kind not in ("original", "annotated"):
        raise HTTPException(400, "Invalid image type")

    column = (
        "image_path"
        if kind == "original"
        else "annotated_image_path"
    )

    with closing(connect()) as conn:

        row = conn.execute(
            f"SELECT {column} FROM images WHERE image_id = ?",
            (image_id,)
        ).fetchone()

    if not row or not row[0]:
        raise HTTPException(404, "Image unavailable")

    root = (
        BASE_DIR / (
            "uploads" if kind == "original" else "results"
        )
    ).resolve()

    path = Path(row[0]).resolve()

    if (
        not path.is_relative_to(root)
        or path.suffix.lower() not in (".jpg", ".jpeg")
        or not path.is_file()
    ):
        raise HTTPException(404, "Image unavailable")

    return FileResponse(
        path,
        media_type="image/jpeg",
        headers={"Cache-Control": "private, no-store"}
    )


@router.get("/api/dashboard/alerts")
def alerts(
    confidence: float = Query(0.70, ge=0, le=1),
    x_api_key: str = Header(default=None)
):

    authenticate(x_api_key)

    with closing(connect()) as conn:

        rows = conn.execute("""
            SELECT
                i.image_id,
                i.camera_id,
                i.processed_at,
                i.model_version,
                MAX(d.confidence) AS confidence
            FROM images i
            JOIN detections d ON i.image_id = d.image_id
            WHERE d.class_name = 'BlackBear'
                AND d.confidence >= ?
                AND i.status = 'completed'
            GROUP BY i.image_id
            ORDER BY i.processed_at DESC, i.image_id DESC
            LIMIT 50
        """, (confidence,)).fetchall()

    return [dict(row) for row in rows]
