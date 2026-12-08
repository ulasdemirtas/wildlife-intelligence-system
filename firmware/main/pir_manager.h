#ifndef PIR_MANAGER_H
#define PIR_MANAGER_H

#include <stdbool.h>
#include <stdint.h>

#include "esp_err.h"
#include "freertos/FreeRTOS.h"

esp_err_t pir_manager_init(void);

bool pir_manager_is_initialized(void);

int pir_manager_get_level(void);

uint32_t pir_manager_wait_for_motion(
    TickType_t timeout
);

#endif
