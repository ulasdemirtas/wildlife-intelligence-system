# Installation Guide

## Hardware Requirements

Camera node:

- ESP32-WROVER camera board
- GC0308 camera sensor
- HC-SR501 PIR motion sensor
- USB programming interface
- Regulated power supply

Inference server:

- Raspberry Pi 4, 8 GB
- Raspberry Pi OS or compatible Linux
- Local Wi-Fi or Ethernet network

Development workstation:

- Ubuntu Linux
- Python
- ESP-IDF 5.5.2
- Git

## Backend Installation

Copy the backend directory to the Raspberry Pi.

Create and activate a Python virtual environment:

    python3 -m venv venv
    source venv/bin/activate

Install the recorded dependencies:

    pip install -r requirements.txt

The requirements file is an environment snapshot from
the original Raspberry Pi deployment. Adjustments may
be required for different operating systems or Python versions.

## Model Installation

The trained model weights are not distributed.

Train or obtain a compatible ten-class YOLO11n model
and export it to NCNN format.

Place the resulting model directory at:

    backend/models/wildlife_10_ncnn_model/

The expected class ordering is:

    0 BlackBear
    1 WildBoar
    2 SikaDeer
    3 RoeDeer
    4 RedFox
    5 RaccoonDog
    6 Dog
    7 MuskDeer
    8 Hare
    9 Weasel

## Database Initialization

From the backend directory:

    python -c "from database import initialize_database; initialize_database()"

## Authentication

Generate a unique API key:

    umask 077
    python -c "import secrets; print(secrets.token_urlsafe(32))" > api_key.txt

Load the key into the server environment:

    export WILDLIFE_API_KEY="$(cat api_key.txt)"

Keep the API key private.

## Start Backend

    python -m uvicorn main:app --host 0.0.0.0 --port 8000

Verify the health endpoint:

    curl http://localhost:8000/health

## Firmware Configuration

Install ESP-IDF 5.5.2.

Activate the environment:

    source ~/esp/esp-idf/export.sh

Enter the firmware directory.

Store the same server API key in:

    ~/.wildlife_api_key

Restrict file permissions:

    chmod 600 ~/.wildlife_api_key

Generate the firmware configuration:

    python3 tools/configure_api.py
    python3 tools/configure_wifi.py
    python3 tools/configure_server.py

Build the firmware:

    idf.py set-target esp32
    idf.py build

Use the supplied sdkconfig as the reference configuration.
Verify PSRAM and dual-core support before flashing.

Flash the firmware using the appropriate serial port:

    idf.py -p /dev/ttyUSB0 flash monitor

## Dashboard

Open the Raspberry Pi server address in a browser,
using port 8000 and the /dashboard path.

Enter the configured API key.

Trigger the PIR sensor and observe the captured images,
inference results and dashboard updates.

## Deployment Notes

The original prototype used a systemd service for
automatic backend startup.

The current repository is a laboratory prototype source
release. Installation on a clean system has not yet
been independently verified.

Do not expose the HTTP service directly to the internet.
