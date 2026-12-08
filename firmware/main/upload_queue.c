#include <string.h>
#include <stdbool.h>

#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"

#include "esp_err.h"
#include "esp_log.h"
#include "esp_timer.h"

#include "upload_queue.h"


static const char *TAG = "UPLOAD_QUEUE";

static QueueHandle_t queue_handle = NULL;


/* ==========================================
 * INITIALIZATION
 * ========================================== */

esp_err_t upload_queue_init(void)
{
    if (queue_handle != NULL) {

        return ESP_OK;
    }

    queue_handle = xQueueCreate(
        UPLOAD_QUEUE_CAPACITY,
        sizeof(upload_job_t)
    );

    if (queue_handle == NULL) {

        ESP_LOGE(TAG, "Queue allocation failed");

        return ESP_ERR_NO_MEM;
    }

    ESP_LOGI(TAG, "Upload queue initialized");

    ESP_LOGI(TAG,
             "Queue capacity: %u",
             (unsigned int)UPLOAD_QUEUE_CAPACITY);

    ESP_LOGI(TAG,
             "Queue item size: %zu bytes",
             sizeof(upload_job_t));

    ESP_LOGI(TAG,
             "Queue payload storage: %zu bytes",
             UPLOAD_QUEUE_CAPACITY *
             sizeof(upload_job_t));

    return ESP_OK;
}


bool upload_queue_is_initialized(void)
{
    return queue_handle != NULL;
}


/* ==========================================
 * PRODUCER INTERFACE
 * ========================================== */

esp_err_t upload_queue_submit(
    upload_job_t *job,
    TickType_t timeout
)
{
    if (job == NULL) {

        return ESP_ERR_INVALID_ARG;
    }

    if (queue_handle == NULL) {

        return ESP_ERR_INVALID_STATE;
    }

    if (job->image.data == NULL ||
        job->image.length == 0) {

        return ESP_ERR_INVALID_ARG;
    }

    job->enqueue_timestamp_us =
        esp_timer_get_time();

    BaseType_t result = xQueueSend(
        queue_handle,
        job,
        timeout
    );

    if (result != pdPASS) {

        ESP_LOGW(TAG, "Queue submission timed out");

        return ESP_ERR_TIMEOUT;
    }

    /*
     * Ownership has transferred to the queue.
     *
     * Clear the producer's local structure
     * without freeing the JPEG buffer.
     */

    memset(job, 0, sizeof(*job));

    return ESP_OK;
}


/* ==========================================
 * CONSUMER INTERFACE
 * ========================================== */

esp_err_t upload_queue_receive(
    upload_job_t *job,
    TickType_t timeout
)
{
    if (job == NULL) {

        return ESP_ERR_INVALID_ARG;
    }

    if (queue_handle == NULL) {

        return ESP_ERR_INVALID_STATE;
    }

    if (job->image.data != NULL) {

        ESP_LOGE(TAG,
                 "Previous upload job not released");

        return ESP_ERR_INVALID_STATE;
    }

    BaseType_t result = xQueueReceive(
        queue_handle,
        job,
        timeout
    );

    if (result != pdPASS) {

        return ESP_ERR_TIMEOUT;
    }

    return ESP_OK;
}


/* ==========================================
 * QUEUE DIAGNOSTICS
 * ========================================== */

size_t upload_queue_pending(void)
{
    if (queue_handle == NULL) {

        return 0;
    }

    return (size_t)uxQueueMessagesWaiting(
        queue_handle
    );
}


size_t upload_queue_available(void)
{
    if (queue_handle == NULL) {

        return 0;
    }

    return (size_t)uxQueueSpacesAvailable(
        queue_handle
    );
}


/* ==========================================
 * JOB MEMORY RELEASE
 * ========================================== */

void upload_job_release(
    upload_job_t *job
)
{
    if (job == NULL) {

        return;
    }

    camera_manager_release_jpeg(
        &job->image
    );

    memset(job, 0, sizeof(*job));
}
