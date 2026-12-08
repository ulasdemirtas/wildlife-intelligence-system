#!/usr/bin/env python3

import json
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent

server = input(
    "Server URL (example: http://192.168.1.100:8000): "
).strip().rstrip("/")

camera = input(
    "Camera ID [camera_01]: "
).strip() or "camera_01"

parsed = urlsplit(server)

if (
    parsed.scheme != "http"
    or not parsed.hostname
    or parsed.username
    or parsed.password
    or parsed.path
    or parsed.query
    or parsed.fragment
):
    raise SystemExit("Invalid HTTP server URL")

if camera not in (
    "camera_01",
    "camera_02",
    "camera_03"
):
    raise SystemExit("Invalid camera ID")

content = f"""#ifndef SERVER_CONFIG_H
#define SERVER_CONFIG_H

#define SERVER_BASE_URL {json.dumps(server)}

#define SERVER_HEALTH_URL SERVER_BASE_URL "/health"

#define CAMERA_ID {json.dumps(camera)}

#define SERVER_UPLOAD_URL SERVER_BASE_URL "/api/v1/cameras/" CAMERA_ID "/images"

#define HTTP_TIMEOUT_MS 5000

#endif
"""

target = ROOT / "main/server_config.h"

target.write_text(content, encoding="utf-8")

print("Server configuration generated successfully.")
