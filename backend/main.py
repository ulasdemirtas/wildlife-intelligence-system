#!/usr/bin/env python3

"""
Wildlife Detection Server
-------------------------

Hardware:
    Raspberry Pi 4 (8GB)

Framework:
    FastAPI + Uvicorn

AI:
    YOLO11n (17 wildlife classes)
    NCNN inference backend

Features:
    - HTTP JPEG image uploads
    - API key authentication
    - Multiple camera support
    - Background inference queue
    - JSON detection results
    - Health monitoring
"""

import os
import json
import uuid
import secrets
import logging

from pathlib import Path
from datetime import datetime, timezone
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import (
    FastAPI,
    Request,
    HTTPException,
    Header
)

from fastapi.responses import JSONResponse

from inference import inference_manager


# ==================================================
# CONFIGURATION
# ==================================================

BASE_DIR = Path(__file__).resolve().parent

UPLOAD_DIR = BASE_DIR / "uploads"

RESULTS_DIR = BASE_DIR / "results"

MAX_IMAGE_SIZE = 2 * 1024 * 1024  # 2 MB

CAMERAS = {
    "camera_01",
    "camera_02",
    "camera_03"
}

API_KEY = os.environ.get("WILDLIFE_API_KEY")


# ==================================================
# LOGGING
# ==================================================

logging.basicConfig(
    level=logging.INFO,
    format=(
        "%(asctime)s | "
        "%(levelname)s | "
        "%(name)s | "
        "%(message)s"
    )
)

logger = logging.getLogger("wildlife.server")


# ==================================================
# AUTHENTICATION
# ==================================================

def authenticate(api_key: Optional[str]):
    """
    Validate the X-API-Key HTTP header.
    """

    if not API_KEY:

        logger.error("Server API key not configured")

        raise HTTPException(
            status_code=503,
            detail="Server API key not configured"
        )

    if (
        api_key is None
        or not secrets.compare_digest(
            api_key,
            API_KEY
        )
    ):

        logger.warning(
            "Unauthorized request rejected"
        )

        raise HTTPException(
            status_code=401,
            detail="Unauthorized"
        )


# ==================================================
# APPLICATION LIFECYCLE
# ==================================================

@asynccontextmanager
async def lifespan(app: FastAPI):

    logger.info(
        "Starting Wildlife Detection Server"
    )

    if not API_KEY:
        raise RuntimeError(
            "WILDLIFE_API_KEY is not configured"
        )

    # Create required directories
    UPLOAD_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    RESULTS_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    # Start YOLO inference worker
    logger.info(
        "Initializing NCNN inference system"
    )

    inference_manager.start()

    logger.info(
        "Wildlife server startup complete"
    )

    try:
        yield

    finally:

        logger.info(
            "Shutting down Wildlife Detection Server"
        )

        inference_manager.stop()


# ==================================================
# FASTAPI APPLICATION
# ==================================================

app = FastAPI(
    title="Wildlife Detection Server",
    description=(
        "Distributed wildlife monitoring system "
        "using ESP32-S3 cameras and Raspberry Pi "
        "YOLO11n inference."
    ),
    version="2.0.0",
    lifespan=lifespan
)


# ==================================================
# HEALTH CHECK
# ==================================================

@app.get("/health")
def health():
    """
    Return server and inference-worker status.
    """

    worker_alive = (
        inference_manager.worker is not None
        and inference_manager.worker.is_alive()
    )

    return {
        "status": (
            "online" if worker_alive else "degraded"
        ),
        "service": "wildlife-server",
        "version": "2.0.0",
        "inference_worker": worker_alive,
        "queue_size": inference_manager.queue_size(),
        "registered_cameras": sorted(CAMERAS)
    }


# ==================================================
# JPEG IMAGE UPLOAD
# ==================================================

@app.post(
    "/api/v1/cameras/{camera_id}/images",
    status_code=201
)
async def receive_image(
    camera_id: str,
    request: Request,
    x_api_key: Optional[str] = Header(default=None)
):
    """
    Receive JPEG image from ESP32-S3 camera.

    Workflow:
        1. Authenticate request
        2. Validate camera ID
        3. Validate content type
        4. Receive JPEG bytes
        5. Validate JPEG markers
        6. Save JPEG
        7. Submit inference job
        8. Return HTTP 201
    """

    # ----------------------------------------------
    # 1. Authentication
    # ----------------------------------------------

    authenticate(x_api_key)

    # ----------------------------------------------
    # 2. Validate camera ID
    # ----------------------------------------------

    if camera_id not in CAMERAS:

        logger.warning(
            "Unknown camera: %s",
            camera_id
        )

        raise HTTPException(
            status_code=404,
            detail="Unknown camera"
        )

    # ----------------------------------------------
    # 3. Validate Content-Type
    # ----------------------------------------------

    content_type = (
        request.headers.get(
            "content-type", ""
        )
        .split(";")[0]
        .strip()
        .lower()
    )

    if content_type != "image/jpeg":

        raise HTTPException(
            status_code=415,
            detail="Content-Type must be image/jpeg"
        )

    # ----------------------------------------------
    # 4. Receive JPEG data
    # ----------------------------------------------

    image_data = bytearray()

    async for chunk in request.stream():

        if (
            len(image_data) + len(chunk)
            > MAX_IMAGE_SIZE
        ):

            logger.warning(
                "Image upload exceeds size limit"
            )

            raise HTTPException(
                status_code=413,
                detail="Image exceeds 2 MB limit"
            )

        image_data.extend(chunk)

    # ----------------------------------------------
    # 5. Validate JPEG markers
    # ----------------------------------------------

    if (
        len(image_data) < 4
        or not image_data.startswith(
            b"\xff\xd8"
        )
        or not image_data.endswith(
            b"\xff\xd9"
        )
    ):

        logger.warning(
            "Invalid JPEG image received"
        )

        raise HTTPException(
            status_code=400,
            detail="Invalid JPEG file"
        )

    # ----------------------------------------------
    # 6. Generate image identifiers
    # ----------------------------------------------

    image_id = uuid.uuid4().hex

    timestamp = datetime.now(
        timezone.utc
    ).strftime(
        "%Y%m%dT%H%M%S%fZ"
    )

    filename = (
        f"{timestamp}_{image_id}.jpg"
    )

    # ----------------------------------------------
    # 7. Create camera directory
    # ----------------------------------------------

    camera_dir = (
        UPLOAD_DIR / camera_id
    )

    try:

        camera_dir.mkdir(
            parents=True,
            exist_ok=True
        )

    except OSError:

        logger.exception(
            "Unable to create camera directory"
        )

        raise HTTPException(
            status_code=507,
            detail="Unable to prepare image storage"
        )

    image_path = (
        camera_dir / filename
    )

    # ----------------------------------------------
    # 8. Save JPEG image
    # ----------------------------------------------

    try:

        with open(
            image_path,
            "xb"
        ) as file:

            file.write(image_data)

    except OSError:

        logger.exception(
            "Unable to save image"
        )

        raise HTTPException(
            status_code=507,
            detail="Unable to store image"
        )

    logger.info(
        "Image saved | camera=%s | image=%s | bytes=%d",
        camera_id,
        image_id,
        len(image_data)
    )

    # ----------------------------------------------
    # 9. Submit image to inference queue
    # ----------------------------------------------

    queued = inference_manager.submit(
        camera_id=camera_id,
        image_id=image_id,
        image_path=image_path
    )

    if not queued:

        logger.error(
            "Inference queue unavailable | image=%s",
            image_id
        )

        # Remove the unqueued upload so the client
        # can retry without leaving duplicate files.
        try:
            image_path.unlink()
        except OSError:
            logger.exception(
                "Unable to remove unqueued image"
            )

        raise HTTPException(
            status_code=503,
            detail=(
                "Inference queue is full "
                "or unavailable"
            ),
            headers={
                "Retry-After": "2"
            }
        )

    logger.info(
        "Inference queued | camera=%s | image=%s",
        camera_id,
        image_id
    )

    # ----------------------------------------------
    # 10. Return HTTP response
    # ----------------------------------------------

    return {
        "status": "queued",
        "camera_id": camera_id,
        "image_id": image_id,
        "filename": filename,
        "size_bytes": len(image_data),
        "queue_size": inference_manager.queue_size(),
        "result_endpoint": (
            f"/api/v1/cameras/"
            f"{camera_id}/images/"
            f"{image_id}/result"
        )
    }


# ==================================================
# GET INFERENCE RESULT
# ==================================================

@app.get(
    "/api/v1/cameras/{camera_id}/images/{image_id}/result"
)
def get_inference_result(
    camera_id: str,
    image_id: str,
    x_api_key: Optional[str] = Header(default=None)
):
    """
    Retrieve inference result for an uploaded image.

    HTTP 200:
        Result is available.

    HTTP 202:
        Result not available yet, or image unknown.
    """

    # Authenticate request
    authenticate(x_api_key)

    # Validate camera ID
    if camera_id not in CAMERAS:

        raise HTTPException(
            status_code=404,
            detail="Unknown camera"
        )

    # Validate UUID hex format
    if (
        len(image_id) != 32
        or any(
            char not in "0123456789abcdef"
            for char in image_id
        )
    ):

        raise HTTPException(
            status_code=400,
            detail="Invalid image ID"
        )

    # Locate JSON result
    result_path = (
        RESULTS_DIR
        / camera_id
        / f"{image_id}.json"
    )

    # Result not yet available
    if not result_path.exists():

        return JSONResponse(
            status_code=202,
            content={
                "status": "pending_or_unknown",
                "camera_id": camera_id,
                "image_id": image_id
            }
        )

    # Read completed result
    try:

        with open(
            result_path,
            "r",
            encoding="utf-8"
        ) as file:

            result_data = json.load(file)

    except (OSError, ValueError):

        logger.exception(
            "Unable to read inference result"
        )

        raise HTTPException(
            status_code=500,
            detail="Unable to read inference result"
        )

    return JSONResponse(
        status_code=200,
        content=result_data
    )


# ==================================================
# ROOT ENDPOINT
# ==================================================

@app.get("/")
def root():

    return {
        "service": "Wildlife Detection Server",
        "version": "2.0.0",
        "status": "running",
        "endpoints": {
            "health": "/health",
            "upload": (
                "/api/v1/cameras/"
                "{camera_id}/images"
            ),
            "result": (
                "/api/v1/cameras/"
                "{camera_id}/images/"
                "{image_id}/result"
            )
        }
    }


# Wildlife monitoring dashboard
from dashboard import router as dashboard_router
app.include_router(dashboard_router)
