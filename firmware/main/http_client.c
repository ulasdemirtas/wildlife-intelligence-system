#include <stdio.h>
#include <stdint.h>
#include <inttypes.h>
#include <limits.h>
#include <string.h>

#include "esp_http_client.h"
#include "esp_log.h"
#include "esp_timer.h"

#include "http_client.h"
#include "server_config.h"
#include "api_secrets.h"
#include "wifi_manager.h"

static const char *TAG = "HTTP_CLIENT";


/* ==========================================
 * HTTP EVENT HANDLER
 * ========================================== */

static esp_err_t http_event_handler(
    esp_http_client_event_t *event
)
{
    switch (event->event_id) {

        case HTTP_EVENT_ERROR:

            ESP_LOGW(TAG, "HTTP event error");
            break;

        case HTTP_EVENT_ON_CONNECTED:

            ESP_LOGI(TAG, "TCP connection established");
            break;

        case HTTP_EVENT_HEADERS_SENT:

            ESP_LOGI(TAG, "HTTP request headers sent");
            break;

        case HTTP_EVENT_ON_DATA:

            fwrite(
                event->data,
                1,
                event->data_len,
                stdout
            );

            break;

        case HTTP_EVENT_ON_FINISH:

            printf("\n");
            ESP_LOGI(TAG, "HTTP response completed");
            break;

        case HTTP_EVENT_DISCONNECTED:

            ESP_LOGI(TAG, "HTTP connection closed");
            break;

        default:
            break;
    }

    return ESP_OK;
}


/* ==========================================
 * SERVER HEALTH CHECK
 * ========================================== */

esp_err_t http_client_check_health(void)
{
    if (!wifi_manager_is_connected()) {

        ESP_LOGW(TAG, "Wi-Fi connection unavailable");

        return ESP_ERR_INVALID_STATE;
    }

    esp_http_client_config_t config = {

        .url = SERVER_HEALTH_URL,

        .method = HTTP_METHOD_GET,

        .timeout_ms = HTTP_TIMEOUT_MS,

        .event_handler = http_event_handler,

        .buffer_size = 1024,

        .buffer_size_tx = 512,

        .disable_auto_redirect = true,
    };

    esp_http_client_handle_t client =
        esp_http_client_init(&config);

    if (client == NULL) {

        ESP_LOGE(TAG, "HTTP client initialization failed");

        return ESP_FAIL;
    }

    ESP_LOGI(TAG, "GET %s", SERVER_HEALTH_URL);

    int64_t start = esp_timer_get_time();

    esp_err_t err =
        esp_http_client_perform(client);

    int64_t elapsed =
        esp_timer_get_time() - start;

    esp_err_t result = ESP_FAIL;

    if (err == ESP_OK) {

        int status =
            esp_http_client_get_status_code(client);

        int64_t content_length =
            esp_http_client_get_content_length(client);

        printf("\n=== HTTP RESPONSE ===\n");

        printf("Status code: %d\n", status);

        printf("Content length: %" PRId64 " bytes\n",
               content_length);

        printf("Request duration: %.2f ms\n",
               elapsed / 1000.0);

        if (status == 200) {

            ESP_LOGI(TAG, "Server health request PASSED");

            result = ESP_OK;

        } else {

            ESP_LOGW(TAG, "Unexpected HTTP status: %d",
                     status);
        }

    } else {

        ESP_LOGE(TAG, "HTTP request failed: %s",
                 esp_err_to_name(err));

        result = err;
    }

    esp_http_client_cleanup(client);

    return result;
}


/* ==========================================
 * AUTHENTICATED JPEG UPLOAD
 * ========================================== */

esp_err_t http_client_upload_jpeg(
    const uint8_t *jpeg_data,
    size_t jpeg_length,
    http_upload_result_t *result
)
{
    if (result == NULL) {
        return ESP_ERR_INVALID_ARG;
    }

    memset(result, 0, sizeof(*result));

    if (jpeg_data == NULL ||
        jpeg_length < 4 ||
        jpeg_length > INT_MAX) {

        ESP_LOGE(TAG, "Invalid JPEG payload");

        return ESP_ERR_INVALID_ARG;
    }

    result->payload_bytes = jpeg_length;

    if (!wifi_manager_is_connected()) {

        ESP_LOGW(TAG, "Wi-Fi unavailable");

        return ESP_ERR_INVALID_STATE;
    }

    bool valid_jpeg =
        jpeg_data[0] == 0xFF &&
        jpeg_data[1] == 0xD8 &&
        jpeg_data[jpeg_length - 2] == 0xFF &&
        jpeg_data[jpeg_length - 1] == 0xD9;

    if (!valid_jpeg) {

        ESP_LOGE(TAG, "Invalid JPEG markers");

        return ESP_ERR_INVALID_ARG;
    }

    esp_http_client_config_t config = {

        .url = SERVER_UPLOAD_URL,

        .method = HTTP_METHOD_POST,

        .timeout_ms = HTTP_TIMEOUT_MS,

        .event_handler = http_event_handler,

        .buffer_size = 1024,

        .buffer_size_tx = 1024,

        .disable_auto_redirect = true,
    };

    esp_http_client_handle_t client =
        esp_http_client_init(&config);

    if (client == NULL) {

        ESP_LOGE(TAG, "HTTP initialization failed");

        return ESP_FAIL;
    }

    esp_err_t err;

    err = esp_http_client_set_header(
        client,
        "Content-Type",
        "image/jpeg"
    );

    if (err != ESP_OK) {
        goto cleanup;
    }

    err = esp_http_client_set_header(
        client,
        "X-API-Key",
        SERVER_API_KEY
    );

    if (err != ESP_OK) {
        goto cleanup;
    }

    err = esp_http_client_set_post_field(
        client,
        (const char *)jpeg_data,
        (int)jpeg_length
    );

    if (err != ESP_OK) {
        goto cleanup;
    }

    ESP_LOGI(TAG, "POST %s", SERVER_UPLOAD_URL);

    ESP_LOGI(
        TAG,
        "Uploading %zu JPEG bytes",
        jpeg_length
    );

    int64_t start = esp_timer_get_time();

    err = esp_http_client_perform(client);

    result->duration_us =
        esp_timer_get_time() - start;

    if (err != ESP_OK) {

        ESP_LOGE(
            TAG,
            "JPEG upload failed: %s",
            esp_err_to_name(err)
        );

        goto cleanup;
    }

    result->status_code =
        esp_http_client_get_status_code(client);

    if (result->status_code == 201) {

        ESP_LOGI(
            TAG,
            "JPEG accepted by server"
        );

        err = ESP_OK;

    } else {

        ESP_LOGW(
            TAG,
            "Unexpected HTTP status: %d",
            result->status_code
        );

        err = ESP_FAIL;
    }

cleanup:

    esp_http_client_cleanup(client);

    return err;
}


/* ==========================================
 * UPLOAD PERFORMANCE DIAGNOSTICS
 * ========================================== */

void http_client_print_upload_result(
    const http_upload_result_t *result
)
{
    if (result == NULL) {
        return;
    }

    printf("\n=== JPEG UPLOAD RESULT ===\n");

    printf(
        "HTTP status: %d\n",
        result->status_code
    );

    printf(
        "JPEG payload size: %zu bytes\n",
        result->payload_bytes
    );

    printf(
        "HTTP duration: %.2f ms\n",
        result->duration_us / 1000.0
    );

    if (result->status_code == 201 &&
        result->duration_us > 0) {

        double seconds =
            result->duration_us / 1000000.0;

        double throughput =
            (result->payload_bytes * 8.0) /
            seconds / 1000.0;

        printf(
            "Effective throughput: %.2f kbit/s\n",
            throughput
        );
    }

    printf(
        "Server acceptance: %s\n",
        result->status_code == 201 ?
        "PASSED" : "FAILED"
    );
}
