#ifndef SERVER_CONFIG_H
#define SERVER_CONFIG_H

#define SERVER_BASE_URL "http://192.0.2.10:8000"

#define SERVER_HEALTH_URL SERVER_BASE_URL "/health"

#define CAMERA_ID "camera_01"

#define SERVER_UPLOAD_URL \
    SERVER_BASE_URL "/api/v1/cameras/" CAMERA_ID "/images"

#define HTTP_TIMEOUT_MS 5000

#endif
