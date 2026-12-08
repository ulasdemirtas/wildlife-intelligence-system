# System Architecture

## Embedded Camera Node

The ESP32 firmware implements an event-driven,
dual-core producer-consumer architecture.

### Capture Task - Core 1

- Receives indexed FreeRTOS PIR notifications.
- Acquires three fresh VGA frames per motion batch.
- Rejects stale camera frames.
- Converts RGB565 images to JPEG.
- Transfers JPEG buffer ownership to the upload queue.

### Upload Task - Core 0

- Receives queued JPEG descriptors.
- Checks Wi-Fi connectivity.
- Sends authenticated HTTP requests.
- Releases JPEG memory.
- Returns upload completion records.

### Synchronization

- Two-slot image upload queue.
- Separate upload completion queue.
- Indexed task notifications for PIR events.
- Explicit ownership of dynamically allocated JPEG buffers.

## Raspberry Pi Backend

The FastAPI server accepts authenticated image uploads
from registered camera identifiers.

Accepted images enter a bounded inference queue.

A background worker uses a persistent YOLO11n NCNN
model to detect wildlife objects.

Inference results are stored as:

- Original JPEG images
- Annotated JPEG images
- JSON inference records
- SQLite image and detection metadata

## Frontend

The HTML, CSS and JavaScript dashboard retrieves
authenticated data through dedicated REST endpoints.

The dashboard presents system status, camera activity,
model provenance, detection statistics, image galleries
and black bear prediction alerts.

## Design Decisions

| Decision | Rationale |
|---|---|
| Software JPEG | GC0308 lacks native JPEG encoding |
| PSRAM | Accommodate VGA frames and JPEG buffers |
| Bounded queues | Prevent unlimited memory growth |
| Concurrent firmware | Overlap acquisition and networking |
| NCNN inference | CPU-based edge AI deployment |
| SQLite | Lightweight persistent metadata storage |
| Native web technologies | Minimize frontend dependencies |
| HTTP REST | Simple local-network integration |
