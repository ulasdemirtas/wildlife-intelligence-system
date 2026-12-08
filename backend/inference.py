#!/usr/bin/env python3

"""
Wildlife Detection Inference Pipeline
-------------------------------------

Hardware:
    Raspberry Pi 4 (8 GB)

Model:
    YOLO11n - 10 wildlife classes

Backend:
    NCNN (CPU)

Features:
    - Single persistent YOLO model
    - Background inference worker
    - Thread-safe bounded queue
    - Automatic wildlife detection
    - JSON detection results
    - YOLO annotated JPEG images
    - Error handling and logging
"""

import json
import logging
import threading

from datetime import datetime, timezone
from pathlib import Path
from queue import Queue, Empty, Full

import cv2

from ultralytics import YOLO
from database import save_result

# ==================================================
# CONFIGURATION
# ==================================================

BASE_DIR = Path(__file__).resolve().parent

MODEL_PATH = BASE_DIR / "models" / "wildlife_10_ncnn_model"

RESULTS_DIR = BASE_DIR / "results"

QUEUE_SIZE = 20

IMAGE_SIZE = 640

CONFIDENCE_THRESHOLD = 0.25

# Save images with YOLO bounding boxes
SAVE_ANNOTATED_IMAGES = True


# ==================================================
# LOGGING
# ==================================================

logger = logging.getLogger("wildlife.inference")


# ==================================================
# INFERENCE MANAGER
# ==================================================

class InferenceManager:

    def __init__(self):

        # Thread-safe inference queue
        self.queue = Queue(maxsize=QUEUE_SIZE)

        # YOLO model instance
        self.model = None

        # Background worker
        self.worker = None

        # Worker shutdown event
        self.stop_event = threading.Event()

        self.running = False

        # Create results directory
        RESULTS_DIR.mkdir(
            parents=True,
            exist_ok=True
        )

    # ==============================================
    # START INFERENCE WORKER
    # ==============================================

    def start(self):

        if self.running:
            return

        logger.info("Loading YOLO11n NCNN model...")

        if not MODEL_PATH.exists():
            raise FileNotFoundError(
                f"Model directory not found: {MODEL_PATH}"
            )

        self.model = YOLO(
            str(MODEL_PATH),
            task="detect"
        )

        self.stop_event.clear()

        self.running = True

        self.worker = threading.Thread(
            target=self._worker_loop,
            name="wildlife-inference",
            daemon=True
        )

        self.worker.start()

        logger.info("Inference worker started")

    # ==============================================
    # STOP INFERENCE WORKER
    # ==============================================

    def stop(self):

        if not self.running:
            return

        logger.info("Stopping inference worker...")

        self.stop_event.set()

        if self.worker is not None:

            self.worker.join(timeout=10)

            if self.worker.is_alive():
                logger.warning(
                    "Inference worker did not finish "
                    "within shutdown timeout"
                )

        self.running = False

        logger.info("Inference manager stopped")

    # ==============================================
    # SUBMIT IMAGE TO QUEUE
    # ==============================================

    def submit(
        self,
        camera_id: str,
        image_id: str,
        image_path: Path
    ):

        if (
            not self.running
            or self.stop_event.is_set()
            or self.worker is None
            or not self.worker.is_alive()
        ):
            logger.error(
                "Inference worker unavailable"
            )
            return False

        job = {
            "camera_id": camera_id,
            "image_id": image_id,
            "image_path": str(image_path)
        }

        try:

            self.queue.put_nowait(job)

            logger.info(
                "Queued image %s from %s | queue=%d",
                image_id,
                camera_id,
                self.queue.qsize()
            )

            return True

        except Full:

            logger.warning(
                "Inference queue full | image=%s",
                image_id
            )

            return False

    # ==============================================
    # BACKGROUND WORKER LOOP
    # ==============================================

    def _worker_loop(self):

        logger.info("Inference worker running")

        while not self.stop_event.is_set():

            try:

                job = self.queue.get(timeout=0.5)

            except Empty:

                continue

            try:

                self._process_image(job)

            except Exception:

                logger.exception(
                    "Inference failed | image=%s",
                    job["image_id"]
                )

                try:
                    self._save_error(job)

                except Exception:
                    logger.exception(
                        "Unable to save inference error result"
                    )

            finally:

                self.queue.task_done()

        logger.info("Inference worker stopped")

    # ==============================================
    # PROCESS IMAGE WITH YOLO
    # ==============================================

    def _process_image(self, job):

        camera_id = job["camera_id"]

        image_id = job["image_id"]

        image_path = Path(job["image_path"])

        logger.info(
            "Processing image | camera=%s | image=%s",
            camera_id,
            image_id
        )

        # ------------------------------------------
        # 1. Run YOLO11n NCNN inference
        # ------------------------------------------

        predictions = self.model.predict(
            source=str(image_path),
            imgsz=IMAGE_SIZE,
            conf=CONFIDENCE_THRESHOLD,
            device="cpu",
            verbose=False
        )

        if not predictions:
            raise RuntimeError(
                f"No inference result for {image_id}"
            )

        # ------------------------------------------
        # 2. Extract YOLO detections
        # ------------------------------------------

        detections = []

        for result in predictions:

            for box in result.boxes:

                class_id = int(
                    box.cls[0].item()
                )

                confidence = float(
                    box.conf[0].item()
                )

                coordinates = [
                    round(float(value), 2)
                    for value in box.xyxy[0].tolist()
                ]

                class_name = result.names[class_id]

                detections.append({
                    "class_id": class_id,
                    "class_name": class_name,
                    "confidence": round(
                        confidence,
                        4
                    ),
                    "bbox_xyxy": coordinates
                })

        # ------------------------------------------
        # 3. Create result directories
        # ------------------------------------------

        camera_result_dir = (
            RESULTS_DIR / camera_id
        )

        camera_result_dir.mkdir(
            parents=True,
            exist_ok=True
        )

        annotated_path = None

        # ------------------------------------------
        # 4. Save YOLO annotated JPEG
        # ------------------------------------------

        if SAVE_ANNOTATED_IMAGES:

            annotated_dir = (
                camera_result_dir / "annotated"
            )

            annotated_dir.mkdir(
                parents=True,
                exist_ok=True
            )

            annotated_path = (
                annotated_dir / f"{image_id}.jpg"
            )

            # Ultralytics built-in annotation:
            # bounding boxes + classes + confidence
            annotated_image = predictions[0].plot(
                boxes=True,
                labels=True,
                conf=True
            )

            saved = cv2.imwrite(
                str(annotated_path),
                annotated_image
            )

            if not saved:
                raise RuntimeError(
                    "Unable to save annotated image: "
                    f"{annotated_path}"
                )

            logger.info(
                "Annotated JPEG saved | %s",
                annotated_path
            )

        # ------------------------------------------
        # 5. Build JSON result
        # ------------------------------------------

        result_data = {
            "image_id": image_id,
            "camera_id": camera_id,
            "image_path": str(image_path),
            "annotated_image_path": (
                str(annotated_path)
                if annotated_path
                else None
            ),
            "processed_at": datetime.now(
                timezone.utc
            ).isoformat(),
            "status": "completed",
            "detection_count": len(detections),
            "detections": detections
        }

        # ------------------------------------------
        # 6. Save JSON result
        # ------------------------------------------

        self._write_result(
            camera_id,
            image_id,
            result_data
        )

        logger.info(
            "Inference complete: %s, detections=%d",
            image_id,
            len(detections)
        )

        # ------------------------------------------
        # 7. Log detected wildlife
        # ------------------------------------------

        for detection in detections:

            logger.info(
                "Detected %s (%.2f)",
                detection["class_name"],
                detection["confidence"]
            )

    # ==============================================
    # SAVE FAILED INFERENCE RESULT
    # ==============================================

    def _save_error(self, job):

        result_data = {
            "image_id": job["image_id"],
            "camera_id": job["camera_id"],
            "image_path": job["image_path"],
            "annotated_image_path": None,
            "processed_at": datetime.now(
                timezone.utc
            ).isoformat(),
            "status": "failed",
            "detection_count": 0,
            "detections": []
        }

        self._write_result(
            job["camera_id"],
            job["image_id"],
            result_data
        )

    # ==============================================
    # WRITE JSON RESULT
    # ==============================================

    def _write_result(
        self,
        camera_id,
        image_id,
        result_data
    ):

        camera_dir = (
            RESULTS_DIR / camera_id
        )

        camera_dir.mkdir(
            parents=True,
            exist_ok=True
        )

        result_path = (
            camera_dir / f"{image_id}.json"
        )

        temporary_path = (
            camera_dir / f"{image_id}.json.tmp"
        )

        with open(
            temporary_path,
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(
                result_data,
                file,
                indent=4
            )

        # Atomic replacement on the same filesystem
        temporary_path.replace(
            result_path
        )

	        # ------------------------------------------
        # Persist inference metadata to SQLite
        # ------------------------------------------

        try:
            save_result(
                result_data,
                model_version="YOLO11n-10class-NCNN-v1"
            )

            logger.info(
                "SQLite result saved: %s",
                image_id
            )

        except Exception:
            logger.exception(
                "SQLite persistence failed for image %s",
                image_id
            )

    # ==============================================
    # GET QUEUE SIZE
    # ==============================================

    def queue_size(self):

        return self.queue.qsize()


# ==================================================
# GLOBAL INFERENCE MANAGER
# ==================================================

inference_manager = InferenceManager()
