#ifndef CAMERA_MANAGER_H
#define CAMERA_MANAGER_H

#include <stddef.h>
#include <stdint.h>
#include <stdbool.h>

#include "esp_err.h"


/* ==========================================
 * JPEG IMAGE DATA STRUCTURE
 * ========================================== */

typedef struct {

    uint8_t *data;

    size_t length;

    size_t raw_length;

    size_t width;

    size_t height;

    int64_t capture_time_us;

    int64_t encoding_time_us;

} camera_jpeg_t;


/* ==========================================
 * PUBLIC CAMERA INTERFACE
 * ========================================== */

esp_err_t camera_manager_init(void);

bool camera_manager_is_initialized(void);

esp_err_t camera_manager_capture_jpeg(
    camera_jpeg_t *image
);

void camera_manager_release_jpeg(
    camera_jpeg_t *image
);

void camera_manager_print_status(void);

void camera_manager_print_image_info(
    const camera_jpeg_t *image
);

esp_err_t camera_manager_deinit(void);

#endif
