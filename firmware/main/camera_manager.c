#include "sdkconfig.h"

#if !defined(CONFIG_SPIRAM) || !CONFIG_SPIRAM
#error "Wildlife camera requires PSRAM support"
#endif

#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include <inttypes.h>

#include "esp_camera.h"
#include "img_converters.h"
#include "esp_log.h"
#include "esp_timer.h"

#include "camera_manager.h"
#include "camera_pins.h"

#define SOFTWARE_JPEG_QUALITY 80

static const char *TAG = "CAMERA_MANAGER";

static bool camera_initialized = false;


/* ==========================================
 * CAMERA INITIALIZATION
 * ========================================== */

esp_err_t camera_manager_init(void)
{
    if (camera_initialized) {
        return ESP_OK;
    }

    camera_config_t config = {

        .pin_pwdn = CAM_PIN_PWDN,
        .pin_reset = CAM_PIN_RESET,

        .pin_xclk = CAM_PIN_XCLK,

        .pin_sccb_sda = CAM_PIN_SIOD,
        .pin_sccb_scl = CAM_PIN_SIOC,

        .pin_d0 = CAM_PIN_D0,
        .pin_d1 = CAM_PIN_D1,
        .pin_d2 = CAM_PIN_D2,
        .pin_d3 = CAM_PIN_D3,
        .pin_d4 = CAM_PIN_D4,
        .pin_d5 = CAM_PIN_D5,
        .pin_d6 = CAM_PIN_D6,
        .pin_d7 = CAM_PIN_D7,

        .pin_vsync = CAM_PIN_VSYNC,
        .pin_href = CAM_PIN_HREF,
        .pin_pclk = CAM_PIN_PCLK,

        .xclk_freq_hz = 10000000,

        .ledc_timer = LEDC_TIMER_0,
        .ledc_channel = LEDC_CHANNEL_0,

        .pixel_format = PIXFORMAT_RGB565,

        .frame_size = FRAMESIZE_VGA,

        .jpeg_quality = 12,

        .fb_count = 1,

        .fb_location = CAMERA_FB_IN_PSRAM,

        .grab_mode = CAMERA_GRAB_WHEN_EMPTY,
    };

    ESP_LOGI(TAG, "Initializing camera");

    esp_err_t err = esp_camera_init(&config);

    if (err != ESP_OK) {

        ESP_LOGE(
            TAG,
            "Camera initialization failed: %s",
            esp_err_to_name(err)
        );

        return err;
    }

    camera_initialized = true;

    ESP_LOGI(TAG, "Camera initialization successful");

    return ESP_OK;
}


/* ==========================================
 * CAMERA STATE
 * ========================================== */

bool camera_manager_is_initialized(void)
{
    return camera_initialized;
}


/* ==========================================
 * CAPTURE AND JPEG ENCODING
 * ========================================== */

esp_err_t camera_manager_capture_jpeg(
    camera_jpeg_t *image
)
{
    if (image == NULL) {
        return ESP_ERR_INVALID_ARG;
    }

    if (!camera_initialized) {
        return ESP_ERR_INVALID_STATE;
    }

    if (image->data != NULL) {

        ESP_LOGE(
            TAG,
            "Previous JPEG buffer must be released"
        );

        return ESP_ERR_INVALID_STATE;
    }

    memset(image, 0, sizeof(*image));

    /* ==========================================
     * FRESH FRAME ACQUISITION
     * ========================================== */

    const uint32_t max_frame_attempts = 3;

    uint32_t discarded_frames = 0;

    int64_t capture_start = esp_timer_get_time();

    camera_fb_t *frame = NULL;

    for (uint32_t attempt = 1;
         attempt <= max_frame_attempts;
         attempt++) {

        frame = esp_camera_fb_get();

        if (frame == NULL) {

            ESP_LOGE(TAG,
                     "Frame acquisition failed on attempt %" PRIu32,
                     attempt);

            return ESP_FAIL;
        }

        int64_t candidate_timestamp_us =
            (int64_t)frame->timestamp.tv_sec * 1000000LL
            + (int64_t)frame->timestamp.tv_usec;

        int64_t now_us = esp_timer_get_time();

        int64_t candidate_age_us =
            now_us - candidate_timestamp_us;

        ESP_LOGI(TAG,
                 "Frame attempt %" PRIu32 " | Age: %.3f ms",
                 attempt,
                 candidate_age_us / 1000.0);

        if (candidate_timestamp_us > 0 &&
            candidate_timestamp_us >= capture_start &&
            candidate_timestamp_us <= now_us) {

            ESP_LOGI(TAG, "FRESH FRAME ACCEPTED");

            break;
        }

        ESP_LOGW(TAG,
                 "Old or invalid frame discarded");

        esp_camera_fb_return(frame);

        frame = NULL;

        discarded_frames++;
    }

    if (frame == NULL) {

        ESP_LOGE(TAG,
                 "Unable to acquire a fresh frame");

        return ESP_ERR_TIMEOUT;
    }

    int64_t capture_elapsed =
        esp_timer_get_time() - capture_start;

    ESP_LOGI(TAG,
             "Discarded frames: %" PRIu32,
             discarded_frames);

    if (frame->format != PIXFORMAT_RGB565 ||
        frame->buf == NULL ||
        frame->len == 0 ||
        frame->width == 0 ||
        frame->height == 0) {

        ESP_LOGE(TAG, "Unexpected frame format or size");

        esp_camera_fb_return(frame);

        return ESP_ERR_INVALID_STATE;
    }

    /* ==========================================
     * FRAME FRESHNESS DIAGNOSTICS
     * ========================================== */

    int64_t frame_timestamp_us =
        (int64_t)frame->timestamp.tv_sec * 1000000LL
        + (int64_t)frame->timestamp.tv_usec;

    int64_t retrieval_timestamp_us =
        capture_start + capture_elapsed;

    int64_t frame_age_us =
        retrieval_timestamp_us - frame_timestamp_us;

    int64_t frame_offset_us =
        frame_timestamp_us - capture_start;

    printf("\n=== FRAME FRESHNESS ===\n");

    printf("Capture request timestamp: %" PRId64 " us\n",
           capture_start);

    printf("Frame timestamp: %" PRId64 " us\n",
           frame_timestamp_us);

    printf("Retrieval timestamp: %" PRId64 " us\n",
           retrieval_timestamp_us);

    printf("Frame retrieval time: %.3f ms\n",
           capture_elapsed / 1000.0);

    printf("Frame age at retrieval: %.3f ms\n",
           frame_age_us / 1000.0);

    printf("Frame offset from request: %.3f ms\n",
           frame_offset_us / 1000.0);

    if (frame_timestamp_us <= 0 || frame_age_us < 0) {

        ESP_LOGW(TAG, "Unexpected frame timestamp");

    } else if (frame_offset_us < 0) {

        ESP_LOGW(TAG,
                 "Frame timestamp predates capture request");

    } else {

        ESP_LOGI(TAG,
                 "Frame timestamp follows capture request");
    }


    size_t raw_length = frame->len;
    size_t width = frame->width;
    size_t height = frame->height;

    uint8_t *jpeg_buffer = NULL;
    size_t jpeg_length = 0;

    int64_t encoding_start = esp_timer_get_time();

    bool success = frame2jpg(
        frame,
        SOFTWARE_JPEG_QUALITY,
        &jpeg_buffer,
        &jpeg_length
    );

    int64_t encoding_elapsed =
        esp_timer_get_time() - encoding_start;

    esp_camera_fb_return(frame);

    if (!success ||
        jpeg_buffer == NULL ||
        jpeg_length < 4) {

        ESP_LOGE(TAG, "JPEG encoding failed");

        free(jpeg_buffer);

        return ESP_FAIL;
    }

    bool valid_jpeg =
        jpeg_buffer[0] == 0xFF &&
        jpeg_buffer[1] == 0xD8 &&
        jpeg_buffer[jpeg_length - 2] == 0xFF &&
        jpeg_buffer[jpeg_length - 1] == 0xD9;

    if (!valid_jpeg) {

        ESP_LOGE(TAG, "Invalid JPEG markers");

        free(jpeg_buffer);

        return ESP_FAIL;
    }

    image->data = jpeg_buffer;
    image->length = jpeg_length;
    image->raw_length = raw_length;
    image->width = width;
    image->height = height;

    image->capture_time_us = capture_elapsed;

    image->encoding_time_us = encoding_elapsed;

    ESP_LOGI(TAG, "JPEG image captured successfully");

    return ESP_OK;
}


/* ==========================================
 * JPEG BUFFER RELEASE
 * ========================================== */

void camera_manager_release_jpeg(
    camera_jpeg_t *image
)
{
    if (image == NULL) {
        return;
    }

    if (image->data != NULL) {

        free(image->data);

        ESP_LOGI(TAG, "JPEG buffer released");
    }

    memset(image, 0, sizeof(*image));
}


/* ==========================================
 * CAMERA STATUS
 * ========================================== */

void camera_manager_print_status(void)
{
    printf("\n=== CAMERA STATUS ===\n");

    if (!camera_initialized) {

        printf("Camera initialized: NO\n");

        return;
    }

    printf("Camera initialized: YES\n");

    sensor_t *sensor = esp_camera_sensor_get();

    if (sensor != NULL) {

        printf(
            "Sensor PID: 0x%04X\n",
            (unsigned int)sensor->id.PID
        );

        printf(
            "Sensor address: 0x%02X\n",
            (unsigned int)sensor->slv_addr
        );

        printf(
            "Frame size enum: %d\n",
            (int)sensor->status.framesize
        );
    }

    printf("Pixel format: RGB565 (configured)\n");

    printf("Resolution: VGA (configured)\n");

    printf("Software JPEG quality: %d\n",
           SOFTWARE_JPEG_QUALITY);
}


/* ==========================================
 * IMAGE DIAGNOSTICS
 * ========================================== */

void camera_manager_print_image_info(
    const camera_jpeg_t *image
)
{
    if (image == NULL ||
        image->data == NULL ||
        image->length == 0) {

        ESP_LOGW(TAG, "No JPEG image available");

        return;
    }

    printf("\n=== JPEG IMAGE INFORMATION ===\n");

    printf("Resolution: %zu x %zu\n",
           image->width,
           image->height);

    printf("Raw size: %zu bytes\n",
           image->raw_length);

    printf("JPEG size: %zu bytes\n",
           image->length);

    printf("Capture time: %.2f ms\n",
           image->capture_time_us / 1000.0);

    printf("Encoding time: %.2f ms\n",
           image->encoding_time_us / 1000.0);

    if (image->raw_length > 0) {

        printf(
            "Compression ratio: %.2f:1\n",
            (double)image->raw_length /
            image->length
        );

        printf(
            "Size reduction: %.2f%%\n",
            100.0 * (
                1.0 -
                (double)image->length /
                image->raw_length
            )
        );
    }

    printf("JPEG buffer: %p\n",
           (void *)image->data);

    printf("JPEG markers: PASSED AT CAPTURE\n");
}


/* ==========================================
 * CAMERA SHUTDOWN
 * ========================================== */

esp_err_t camera_manager_deinit(void)
{
    if (!camera_initialized) {
        return ESP_OK;
    }

    esp_err_t err = esp_camera_deinit();

    if (err != ESP_OK) {

        ESP_LOGE(
            TAG,
            "Camera shutdown failed: %s",
            esp_err_to_name(err)
        );

        return err;
    }

    camera_initialized = false;

    ESP_LOGI(TAG, "Camera resources released");

    return ESP_OK;
}
