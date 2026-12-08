#include <stdio.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdlib.h>
#include <inttypes.h>

#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/queue.h"

#include "esp_err.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "esp_heap_caps.h"

#include "camera_manager.h"
#include "wifi_manager.h"
#include "http_client.h"
#include "pir_manager.h"
#include "server_config.h"
#include "upload_queue.h"


#define FIRMWARE_VERSION        "1.0.0"
#define BURST_IMAGES            3

#define CAPTURE_CORE            1
#define UPLOAD_CORE             0

#define CAPTURE_PRIORITY        5
#define UPLOAD_PRIORITY         4

#define CAPTURE_STACK_SIZE      8192
#define UPLOAD_STACK_SIZE       8192

#define WIFI_WAIT_MS            30000
#define QUEUE_TIMEOUT_MS        3000
#define UPLOAD_RECONNECT_MS     10000


static const char *TAG = "WILDLIFE_V1";


typedef struct {

    uint32_t burst_id;
    uint32_t image_index;

    bool success;

    size_t uploaded_bytes;

    int64_t total_time_us;

} upload_completion_t;


static QueueHandle_t completion_queue = NULL;


/* ==========================================
 * MEMORY MONITORING
 * ========================================== */

static void print_memory(void)
{
    printf("\n=== SYSTEM MEMORY ===\n");

    printf("Internal free: %zu bytes\n",
           heap_caps_get_free_size(
               MALLOC_CAP_INTERNAL |
               MALLOC_CAP_8BIT
           ));

    printf("Internal minimum: %zu bytes\n",
           heap_caps_get_minimum_free_size(
               MALLOC_CAP_INTERNAL |
               MALLOC_CAP_8BIT
           ));

    printf("Internal largest: %zu bytes\n",
           heap_caps_get_largest_free_block(
               MALLOC_CAP_INTERNAL |
               MALLOC_CAP_8BIT
           ));

    printf("PSRAM free: %zu bytes\n",
           heap_caps_get_free_size(
               MALLOC_CAP_SPIRAM
           ));

    printf("Queue pending: %zu\n",
           upload_queue_pending());

    printf("Task stack watermark: %u bytes\n",
           (unsigned int)
           uxTaskGetStackHighWaterMark(NULL));
}


/* ==========================================
 * HTTP UPLOAD TASK — CORE 0
 * ========================================== */

static void upload_task(void *arg)
{
    ESP_LOGI(TAG,
             "Upload task started on core %d",
             xPortGetCoreID());

    uint32_t successful = 0;
    uint32_t failed = 0;

    while (true) {

        upload_job_t job = {0};

        esp_err_t err =
            upload_queue_receive(
                &job,
                portMAX_DELAY
            );

        if (err != ESP_OK) {

            vTaskDelay(1);
            continue;
        }

        upload_completion_t completion = {
            .burst_id = job.burst_id,
            .image_index = job.image_index,
            .success = false
        };

        ESP_LOGI(
            TAG,
            "UPLOAD | Burst %" PRIu32
            " | Image %" PRIu32
            " | %zu bytes",
            job.burst_id,
            job.image_index,
            job.image.length
        );

        if (!wifi_manager_is_connected()) {

            ESP_LOGW(
                TAG,
                "Waiting for Wi-Fi recovery"
            );

            wifi_manager_wait_connected(
                UPLOAD_RECONNECT_MS
            );
        }

        if (wifi_manager_is_connected()) {

            http_upload_result_t result = {0};

            err = http_client_upload_jpeg(
                job.image.data,
                job.image.length,
                &result
            );

            if (err == ESP_OK) {

                completion.success = true;

                completion.uploaded_bytes =
                    job.image.length;

                successful++;

                ESP_LOGI(
                    TAG,
                    "UPLOAD SUCCESS | HTTP %d"
                    " | %.2f ms",
                    result.status_code,
                    result.duration_us / 1000.0
                );
            }
        }

        if (!completion.success) {

            failed++;

            ESP_LOGW(
                TAG,
                "UPLOAD FAILED | Burst %" PRIu32
                " | Image %" PRIu32,
                job.burst_id,
                job.image_index
            );
        }

        completion.total_time_us =
            esp_timer_get_time() -
            job.request_timestamp_us;


        /* Consumer releases its JPEG buffer */

        upload_job_release(&job);


        /* Report completion to capture task */

        if (xQueueSend(
                completion_queue,
                &completion,
                portMAX_DELAY
            ) != pdPASS) {

            ESP_LOGE(TAG,
                     "Completion queue failure");

            abort();
        }

        ESP_LOGI(
            TAG,
            "Upload totals: success=%" PRIu32
            " failed=%" PRIu32
            " stack=%u",
            successful,
            failed,
            (unsigned int)
            uxTaskGetStackHighWaterMark(NULL)
        );
    }
}


/* ==========================================
 * CAMERA AND PIR TASK — CORE 1
 * ========================================== */

static void capture_task(void *arg)
{
    ESP_LOGI(TAG,
             "Capture task started on core %d",
             xPortGetCoreID());


    /*
     * PIR initialization must occur inside
     * the task that receives notifications.
     */

    ESP_ERROR_CHECK(pir_manager_init());

    uint32_t burst_id = 0;

    uint32_t total_motion_events = 0;
    uint32_t total_captured = 0;
    uint32_t total_uploaded = 0;

    ESP_LOGI(TAG, "SYSTEM READY");

    print_memory();

    while (true) {

        ESP_LOGI(TAG, "Waiting for PIR motion");

        uint32_t events =
            pir_manager_wait_for_motion(
                portMAX_DELAY
            );

        if (events == 0) {
            continue;
        }

        total_motion_events += events;

        burst_id++;

        uint32_t captured = 0;
        uint32_t queued = 0;
        uint32_t uploaded = 0;

        uint64_t accepted_bytes = 0;

        int64_t burst_start =
            esp_timer_get_time();

        printf("\n================================\n");

        printf("MOTION BURST %" PRIu32 "\n",
               burst_id);

        printf("Pending motion events: %" PRIu32 "\n",
               events);

        printf("================================\n");


        for (uint32_t index = 1;
             index <= BURST_IMAGES;
             index++) {

            upload_job_t job = {0};

            job.burst_id = burst_id;
            job.image_index = index;

            job.request_timestamp_us =
                esp_timer_get_time();

            ESP_LOGI(
                TAG,
                "CAPTURE | Burst %" PRIu32
                " | Image %" PRIu32 "/%d",
                burst_id,
                index,
                BURST_IMAGES
            );

            esp_err_t err =
                camera_manager_capture_jpeg(
                    &job.image
                );

            if (err != ESP_OK) {

                ESP_LOGE(
                    TAG,
                    "Capture failed: %s",
                    esp_err_to_name(err)
                );

                upload_job_release(&job);

                continue;
            }

            captured++;
            total_captured++;

            ESP_LOGI(
                TAG,
                "JPEG ready | %zu bytes"
                " | Capture %.2f ms"
                " | Encode %.2f ms",
                job.image.length,
                job.image.capture_time_us /
                1000.0,
                job.image.encoding_time_us /
                1000.0
            );

            err = upload_queue_submit(
                &job,
                pdMS_TO_TICKS(
                    QUEUE_TIMEOUT_MS
                )
            );

            if (err != ESP_OK) {

                ESP_LOGW(
                    TAG,
                    "Queue submission failed"
                );

                upload_job_release(&job);

                continue;
            }

            queued++;

            ESP_LOGI(
                TAG,
                "Image queued | Pending: %zu",
                upload_queue_pending()
            );

            vTaskDelay(1);
        }


        /*
         * Collect one completion for every
         * successfully submitted image.
         */

        for (uint32_t i = 0;
             i < queued;
             i++) {

            upload_completion_t completion = {0};

            if (xQueueReceive(
                    completion_queue,
                    &completion,
                    portMAX_DELAY
                ) != pdPASS) {

                abort();
            }

            if (completion.burst_id != burst_id) {

                ESP_LOGE(TAG,
                         "Burst ID mismatch");

                abort();
            }

            if (completion.success) {

                uploaded++;
                total_uploaded++;

                accepted_bytes +=
                    completion.uploaded_bytes;
            }
        }


        int64_t elapsed =
            esp_timer_get_time() -
            burst_start;

        printf("\n=== BURST SUMMARY ===\n");

        printf("Burst ID: %" PRIu32 "\n",
               burst_id);

        printf("Requested images: %d\n",
               BURST_IMAGES);

        printf("Captured: %" PRIu32 "\n",
               captured);

        printf("Queued: %" PRIu32 "\n",
               queued);

        printf("Uploaded: %" PRIu32 "\n",
               uploaded);

        printf("Capture failures: %" PRIu32 "\n",
               BURST_IMAGES - captured);

        printf("Queue failures: %" PRIu32 "\n",
               captured - queued);

        printf("Upload failures: %" PRIu32 "\n",
               queued - uploaded);

        printf("Accepted bytes: %" PRIu64 "\n",
               accepted_bytes);

        printf("Burst duration: %.2f ms\n",
               elapsed / 1000.0);

        printf("Total motion events: %" PRIu32 "\n",
               total_motion_events);

        printf("Total captured: %" PRIu32 "\n",
               total_captured);

        printf("Total uploaded: %" PRIu32 "\n",
               total_uploaded);

        if (uploaded == BURST_IMAGES) {

            ESP_LOGI(TAG,
                     "BURST COMPLETED SUCCESSFULLY");

        } else {

            ESP_LOGW(TAG,
                     "BURST COMPLETED WITH LOSSES");
        }

        print_memory();
    }
}


/* ==========================================
 * APPLICATION ENTRY POINT
 * ========================================== */

void app_main(void)
{
    printf("\n================================\n");
    printf("WILDLIFE CAMERA V%s\n",
           FIRMWARE_VERSION);

    printf("Concurrent PIR Camera Node\n");
    printf("================================\n");

    printf("Camera ID: %s\n", CAMERA_ID);

    ESP_ERROR_CHECK(camera_manager_init());

    ESP_ERROR_CHECK(wifi_manager_init());

    if (!wifi_manager_wait_connected(
            WIFI_WAIT_MS
        )) {

        ESP_LOGW(TAG,
                 "Initial Wi-Fi unavailable");

    } else {

        wifi_manager_print_status();

        if (http_client_check_health() != ESP_OK) {

            ESP_LOGW(TAG,
                     "Server initially unavailable");
        }
    }

    ESP_ERROR_CHECK(upload_queue_init());

    completion_queue = xQueueCreate(
        BURST_IMAGES,
        sizeof(upload_completion_t)
    );

    if (completion_queue == NULL) {

        ESP_LOGE(TAG,
                 "Completion queue allocation failed");

        abort();
    }

    if (xTaskCreatePinnedToCore(
            upload_task,
            "upload_task",
            UPLOAD_STACK_SIZE,
            NULL,
            UPLOAD_PRIORITY,
            NULL,
            UPLOAD_CORE
        ) != pdPASS) {

        abort();
    }

    if (xTaskCreatePinnedToCore(
            capture_task,
            "capture_task",
            CAPTURE_STACK_SIZE,
            NULL,
            CAPTURE_PRIORITY,
            NULL,
            CAPTURE_CORE
        ) != pdPASS) {

        abort();
    }

    ESP_LOGI(TAG,
             "Concurrent application initialized");
}
