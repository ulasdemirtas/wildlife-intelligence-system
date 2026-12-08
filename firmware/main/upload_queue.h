#ifndef UPLOAD_QUEUE_H
#define UPLOAD_QUEUE_H

#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>

#include "esp_err.h"

#include "freertos/FreeRTOS.h"

#include "camera_manager.h"


#define UPLOAD_QUEUE_CAPACITY 2


/* ==========================================
 * UPLOAD JOB DATA STRUCTURE
 * ========================================== */

typedef struct {

    camera_jpeg_t image;

    uint32_t burst_id;

    uint32_t image_index;

    int64_t request_timestamp_us;

    int64_t enqueue_timestamp_us;

} upload_job_t;


/* ==========================================
 * PUBLIC QUEUE INTERFACE
 * ========================================== */

esp_err_t upload_queue_init(void);

bool upload_queue_is_initialized(void);

esp_err_t upload_queue_submit(
    upload_job_t *job,
    TickType_t timeout
);

esp_err_t upload_queue_receive(
    upload_job_t *job,
    TickType_t timeout
);

size_t upload_queue_pending(void);

size_t upload_queue_available(void);

void upload_job_release(
    upload_job_t *job
);

#endif
