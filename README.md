# Wildlife Intelligence System

## Distributed Embedded AI and Computer Vision Platform

**Version 1.0 | Laboratory-Validated Engineering Prototype**

Developed by Ulas Demirtas.

An end-to-end distributed wildlife monitoring system combining
embedded camera nodes, concurrent firmware, authenticated network
communication, edge AI inference, persistent data storage and
a browser-based monitoring dashboard.

## Project Overview

This project demonstrates the design and implementation of an
integrated embedded AI system, from physical sensor activation
and image acquisition to centralized object detection and
visual monitoring.

## System Architecture

    PIR Motion Sensor
            |
    ESP32 Capture Task - Core 1
            |
    GC0308 Camera / JPEG Encoder
            |
    FreeRTOS Upload Queue
            |
    HTTP Upload Task - Core 0
            |
        Wi-Fi / TCP-IP
            |
    Raspberry Pi 4 FastAPI Server
            |
    Bounded Inference Queue
            |
    YOLO11n NCNN Inference
            |
    SQLite Database + Annotated Images
            |
    Web Monitoring Dashboard
            |
    Black Bear Prediction Alerts

The architecture also supports independent software-emulated
camera nodes communicating with the centralized inference server.

## Technology Stack

| Domain | Technologies |
|---|---|
| Embedded hardware | ESP32-WROVER, GC0308, HC-SR501 |
| Embedded software | C, ESP-IDF 5.5.2, FreeRTOS |
| Networking | Wi-Fi, TCP/IP, HTTP, REST API |
| Concurrency | Pinned tasks, queues, indexed notifications |
| AI development | Python, PyTorch, Ultralytics YOLO11n |
| GPU training | NVIDIA GTX 1650, CUDA |
| Edge inference | NCNN, Raspberry Pi 4 |
| Backend | Python, FastAPI, Uvicorn |
| Database | SQLite |
| Frontend | HTML, CSS, JavaScript |
| Deployment | Linux, systemd |

## Embedded Firmware

- Dual-core producer-consumer architecture.
- Interrupt-driven PIR motion detection.
- Three-image motion-triggered capture bursts.
- VGA 640 x 480 RGB565 image acquisition.
- Software JPEG compression.
- Stale-frame rejection using monotonic timestamps.
- Bounded cross-core upload queue.
- Explicit JPEG buffer ownership and memory management.
- PSRAM utilization.
- Automatic Wi-Fi reconnection implementation.
- Authenticated HTTP image uploads.
- Capture and upload failure handling.

## Artificial Intelligence

Three wildlife detection configurations were explored:

1. BlackBear-only object detection.
2. Seventeen-class wildlife object detection.
3. Ten-class wildlife detection deployed to the edge.

### Final Model

| Parameter | Value |
|---|---|
| Model | YOLO11n |
| Classes | 10 |
| Dataset images | 16,372 |
| Training images | 13,076 |
| Validation images | 1,629 |
| Test images | 1,667 |
| Training epochs | 100 |
| GPU | NVIDIA GTX 1650 Mobile |
| Training duration | 25.36 hours |
| Deployment format | NCNN FP32 |

### Supported Classes

BlackBear, WildBoar, SikaDeer, RoeDeer, RedFox,
RaccoonDog, Dog, MuskDeer, Hare and Weasel.

### Held-Out Test Performance

| Metric | Result |
|---|---:|
| Precision | 97.6% |
| Recall | 97.2% |
| mAP@50 | 98.4% |
| mAP@50-95 | 86.4% |
| BlackBear recall | 98.1% |
| BlackBear mAP@50 | 98.6% |

These metrics describe the prepared test dataset.
They do not establish real-world outdoor detection accuracy.

### Training Evidence

![Training Results](machine-learning/evaluation/training/results.png)

### Test Precision-Recall Curve

![Precision Recall](machine-learning/evaluation/test/BoxPR_curve.png)

### Test Confusion Matrix

![Confusion Matrix](machine-learning/evaluation/test/confusion_matrix.png)

## Embedded Performance

| Metric | Result |
|---|---:|
| Sequential three-image burst | 5.032 seconds |
| Concurrent three-image burst | 4.031 seconds |
| Burst duration reduction | 19.9% |
| Throughput improvement | 24.8% |
| Cross-core diagnostic jobs | 100/100 |
| Diagnostic PSRAM recovery | 100% |
| Upload queue capacity | 2 |

Sequential and concurrent measurements were obtained
under different network conditions. The comparison
is observational rather than a controlled benchmark.

## Raspberry Pi Backend

- FastAPI REST interface.
- API-key authentication.
- Multiple camera identification.
- Bounded background inference queue.
- Persistent NCNN model instance.
- JPEG image storage.
- Bounding box annotation.
- SQLite database persistence.
- Model version traceability.
- Server health and resource monitoring.

## Monitoring Dashboard

The browser-based dashboard provides:

- Live server status.
- Camera activity monitoring.
- Original and annotated images.
- Detection history and confidence filtering.
- Model version filtering.
- Animal prediction statistics.
- Black bear prediction alerts.
- Optional browser audio notifications.
- CPU temperature, RAM and storage monitoring.
- Automatic five-second refresh.

## Multi-Camera Integration

The system was demonstrated with one physical ESP32
camera and two software-emulated camera identities.

Four concurrent software-camera uploads were accepted
within 327 milliseconds.

All four inference jobs completed successfully.

Five prerecorded black bear test images produced
BlackBear predictions with confidence scores ranging
from 89.59% to 93.85%.

## Repository Structure

| Directory | Description |
|---|---|
| firmware/ | ESP32 production firmware |
| backend/ | Raspberry Pi inference server |
| backend/web/ | Browser monitoring dashboard |
| machine-learning/ | Dataset preparation and evaluation |
| tests/ | Integration testing and camera simulation |
| docs/ | Engineering documentation |

## Security and Privacy

Network credentials, API keys, private camera images,
databases and credential-containing firmware binaries
are excluded from the public repository.

The prototype uses HTTP on a trusted local network.

Training datasets and model weights are not distributed
pending verification of applicable licenses.

## Known Limitations

- Outdoor wildlife validation has not been completed.
- Weatherproofing is not implemented.
- Indoor objects can generate false-positive predictions.
- Camera activity is inferred from image processing.
- True periodic camera heartbeat is not implemented.
- Automatic Wi-Fi reconnection is implemented but not
  verified through a controlled outage test.
- Failed uploads are not persistently stored for retry.
- Long-duration memory stability requires validation.
- Browser alerts require an active dashboard session.
- The system is not a certified wildlife safety system.

## Future Development

- Outdoor deployment and environmental protection.
- Hard-negative dataset collection.
- Regional wildlife dataset adaptation.
- Camera heartbeat and telemetry.
- Persistent offline image storage.
- HTTPS and individual camera authentication.
- Battery and solar-powered operation.
- Independent field evaluation.

## Author

**Ulas Demirtas**

Computer Science | Embedded Systems | Applied AI |
Networking | Computer Vision

