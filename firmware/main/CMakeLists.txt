idf_component_register(
    SRCS
        "wildlife_production.c"
        "camera_manager.c"
        "wifi_manager.c"
        "http_client.c"
        "pir_manager.c"
        "upload_queue.c"

    INCLUDE_DIRS "."

    PRIV_REQUIRES
        espressif__esp32-camera
        esp_driver_gpio
        esp_wifi
        esp_netif
        esp_event
        esp_http_client
        esp_timer
        nvs_flash
        esp_system
        esp_psram
        heap
        freertos
        log
)
