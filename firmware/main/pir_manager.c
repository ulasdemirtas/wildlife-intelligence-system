#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#include "driver/gpio.h"
#include "esp_err.h"
#include "esp_log.h"
#include "esp_attr.h"
#include "esp_intr_alloc.h"

#include "pir_config.h"
#include "pir_manager.h"

#define PIR_NOTIFICATION_INDEX 1

#if configTASK_NOTIFICATION_ARRAY_ENTRIES <= PIR_NOTIFICATION_INDEX
#error "Insufficient FreeRTOS notification array entries"
#endif

static const char *TAG = "PIR_MANAGER";

static bool pir_initialized = false;

static DRAM_ATTR TaskHandle_t motion_task_handle = NULL;


/* Private interrupt handler */

static void IRAM_ATTR pir_isr_handler(void *arg)
{
    BaseType_t higher_priority_task_woken = pdFALSE;

    vTaskNotifyGiveIndexedFromISR(
        motion_task_handle,
        PIR_NOTIFICATION_INDEX,
        &higher_priority_task_woken
    );

    if (higher_priority_task_woken == pdTRUE) {
        portYIELD_FROM_ISR();
    }
}


/* Initialize PIR subsystem */

esp_err_t pir_manager_init(void)
{
    if (pir_initialized) {

        if (motion_task_handle !=
            xTaskGetCurrentTaskHandle()) {

            return ESP_ERR_INVALID_STATE;
        }

        return ESP_OK;
    }

    gpio_config_t gpio_conf = {
        .pin_bit_mask = (1ULL << PIR_GPIO),
        .mode = GPIO_MODE_INPUT,
        .pull_up_en = GPIO_PULLUP_DISABLE,
        .pull_down_en = GPIO_PULLDOWN_ENABLE,
        .intr_type = GPIO_INTR_DISABLE
    };

    esp_err_t err = gpio_config(&gpio_conf);

    if (err != ESP_OK) {
        return err;
    }

    ESP_LOGI(TAG, "GPIO configured: %d", PIR_GPIO);

    ESP_LOGI(TAG,
             "Sensor warm-up: %d ms",
             PIR_WARMUP_MS);

    vTaskDelay(pdMS_TO_TICKS(PIR_WARMUP_MS));

    motion_task_handle = xTaskGetCurrentTaskHandle();

    err = gpio_install_isr_service(
        ESP_INTR_FLAG_LOWMED | ESP_INTR_FLAG_IRAM
    );

    bool service_owned = (err == ESP_OK);

    if (err != ESP_OK &&
        err != ESP_ERR_INVALID_STATE) {

        motion_task_handle = NULL;
        return err;
    }

    err = gpio_isr_handler_add(
        PIR_GPIO,
        pir_isr_handler,
        NULL
    );

    if (err != ESP_OK) {
        goto cleanup_service;
    }

    err = gpio_set_intr_type(
        PIR_GPIO,
        GPIO_INTR_POSEDGE
    );

    if (err != ESP_OK) {
        goto cleanup_handler;
    }

    err = gpio_intr_enable(PIR_GPIO);

    if (err != ESP_OK) {
        goto cleanup_handler;
    }

    pir_initialized = true;

    ESP_LOGI(TAG, "PIR manager initialized");

    ESP_LOGI(TAG,
             "Dedicated notification index: %d",
             PIR_NOTIFICATION_INDEX);
    ESP_LOGI(TAG, "Rising-edge interrupt enabled");
    ESP_LOGI(TAG, "Initial GPIO state: %d",
             gpio_get_level(PIR_GPIO));

    return ESP_OK;

cleanup_handler:

    gpio_intr_disable(PIR_GPIO);
    gpio_isr_handler_remove(PIR_GPIO);

cleanup_service:

    if (service_owned) {
        gpio_uninstall_isr_service();
    }

    motion_task_handle = NULL;

    return err;
}


/* Return initialization status */

bool pir_manager_is_initialized(void)
{
    return pir_initialized;
}


/* Read current sensor state */

int pir_manager_get_level(void)
{
    if (!pir_initialized) {
        return -1;
    }

    return gpio_get_level(PIR_GPIO);
}


/* Wait for motion notification */

uint32_t pir_manager_wait_for_motion(
    TickType_t timeout
)
{
    if (!pir_initialized) {
        ESP_LOGE(TAG, "PIR manager not initialized");
        return 0;
    }

    if (xTaskGetCurrentTaskHandle() !=
        motion_task_handle) {

        ESP_LOGE(TAG, "Invalid calling task");
        return 0;
    }

    return ulTaskNotifyTakeIndexed(
        PIR_NOTIFICATION_INDEX,
        pdTRUE,
        timeout
    );
}
