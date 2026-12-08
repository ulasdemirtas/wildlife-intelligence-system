#ifndef WIFI_MANAGER_H
#define WIFI_MANAGER_H

#include <stdbool.h>
#include "esp_err.h"

esp_err_t wifi_manager_init(void);

bool wifi_manager_wait_connected(
    unsigned int timeout_ms
);

bool wifi_manager_is_connected(void);

void wifi_manager_print_status(void);

#endif
