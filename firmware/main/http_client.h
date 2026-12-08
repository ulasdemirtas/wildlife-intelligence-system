#ifndef WILDLIFE_HTTP_CLIENT_H
#define WILDLIFE_HTTP_CLIENT_H

#include <stddef.h>
#include <stdint.h>

#include "esp_err.h"


/* ==========================================
 * HTTP UPLOAD RESULT
 * ========================================== */

typedef struct {

    int status_code;

    size_t payload_bytes;

    int64_t duration_us;

} http_upload_result_t;


/* ==========================================
 * PUBLIC HTTP INTERFACE
 * ========================================== */

esp_err_t http_client_check_health(void);

esp_err_t http_client_upload_jpeg(
    const uint8_t *jpeg_data,
    size_t jpeg_length,
    http_upload_result_t *result
);

void http_client_print_upload_result(
    const http_upload_result_t *result
);

#endif
