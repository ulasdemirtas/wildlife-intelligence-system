#include <stdio.h>
#include <stdint.h>
#include <string.h>

#include "freertos/FreeRTOS.h"
#include "freertos/event_groups.h"

#include "esp_wifi.h"
#include "esp_event.h"
#include "esp_netif.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "nvs_flash.h"

#include "wifi_manager.h"
#include "network_secrets.h"

#define WIFI_CONNECTED_BIT BIT0
#define WIFI_RECONNECT_DELAY_US 3000000ULL

static const char *TAG = "WIFI_MANAGER";

static EventGroupHandle_t wifi_events = NULL;
static esp_netif_t *station_netif = NULL;

static esp_timer_handle_t reconnect_timer = NULL;


/* Schedule a delayed connection attempt */

static void schedule_reconnect(void)
{
    if (reconnect_timer == NULL) {
        return;
    }

    esp_err_t err = esp_timer_start_once(
        reconnect_timer,
        WIFI_RECONNECT_DELAY_US
    );

    if (err != ESP_OK &&
        err != ESP_ERR_INVALID_STATE) {

        ESP_LOGE(TAG,
                 "Reconnect timer failed: %s",
                 esp_err_to_name(err));
    }
}


/* Timer callback runs outside the Wi-Fi event handler */

static void reconnect_callback(void *arg)
{
    wifi_ap_record_t ap_info;

    if (esp_wifi_sta_get_ap_info(&ap_info) == ESP_OK) {
        return;
    }

    ESP_LOGI(TAG, "Attempting Wi-Fi reconnection");

    esp_err_t err = esp_wifi_connect();

    if (err != ESP_OK) {

        ESP_LOGW(TAG,
                 "Reconnect request failed: %s",
                 esp_err_to_name(err));

        schedule_reconnect();
    }
}


/* =====================================================
 * WIFI EVENT HANDLER
 * ===================================================== */

static void wifi_event_handler(
    void *arg,
    esp_event_base_t event_base,
    int32_t event_id,
    void *event_data
)
{
    if (event_base == WIFI_EVENT &&
        event_id == WIFI_EVENT_STA_START) {

        ESP_LOGI(TAG, "Wi-Fi station started");

        esp_err_t err = esp_wifi_connect();

        if (err != ESP_OK) {
            ESP_LOGE(TAG, "Connect request failed: %s",
                     esp_err_to_name(err));

            schedule_reconnect();
        }
    }

    else if (event_base == WIFI_EVENT &&
             event_id == WIFI_EVENT_STA_CONNECTED) {

        if (esp_timer_is_active(reconnect_timer)) {
            esp_timer_stop(reconnect_timer);
        }

        ESP_LOGI(TAG, "Connected to access point");
        ESP_LOGI(TAG, "Waiting for DHCP address");
    }

    else if (event_base == WIFI_EVENT &&
             event_id == WIFI_EVENT_STA_DISCONNECTED) {

        wifi_event_sta_disconnected_t *event =
            (wifi_event_sta_disconnected_t *)event_data;

        xEventGroupClearBits(
            wifi_events,
            WIFI_CONNECTED_BIT
        );

        ESP_LOGW(
            TAG,
            "Wi-Fi disconnected, reason: %u",
            (unsigned int)event->reason
        );

        ESP_LOGI(TAG,
                 "Scheduling Wi-Fi reconnection");

        schedule_reconnect();
    }

    else if (event_base == IP_EVENT &&
             event_id == IP_EVENT_STA_GOT_IP) {

        ip_event_got_ip_t *event =
            (ip_event_got_ip_t *)event_data;

        ESP_LOGI(
            TAG,
            "IP address: " IPSTR,
            IP2STR(&event->ip_info.ip)
        );

        xEventGroupSetBits(
            wifi_events,
            WIFI_CONNECTED_BIT
        );
    }

    else if (event_base == IP_EVENT &&
             event_id == IP_EVENT_STA_LOST_IP) {

        xEventGroupClearBits(
            wifi_events,
            WIFI_CONNECTED_BIT
        );

        ESP_LOGW(TAG, "IP address lost");
    }
}


/* =====================================================
 * WIFI INITIALIZATION
 * ===================================================== */

esp_err_t wifi_manager_init(void)
{
    esp_err_t err = nvs_flash_init();

    if (err != ESP_OK) {
        ESP_LOGE(TAG, "NVS initialization failed: %s",
                 esp_err_to_name(err));
        return err;
    }

    wifi_events = xEventGroupCreate();

    if (wifi_events == NULL) {
        return ESP_ERR_NO_MEM;
    }

    ESP_ERROR_CHECK(esp_netif_init());

    ESP_ERROR_CHECK(
        esp_event_loop_create_default()
    );

    station_netif =
        esp_netif_create_default_wifi_sta();

    if (station_netif == NULL) {
        return ESP_FAIL;
    }

    wifi_init_config_t init_config =
        WIFI_INIT_CONFIG_DEFAULT();

    ESP_ERROR_CHECK(
        esp_wifi_init(&init_config)
    );

    ESP_ERROR_CHECK(
        esp_event_handler_register(
            WIFI_EVENT,
            ESP_EVENT_ANY_ID,
            wifi_event_handler,
            NULL
        )
    );

    ESP_ERROR_CHECK(
        esp_event_handler_register(
            IP_EVENT,
            ESP_EVENT_ANY_ID,
            wifi_event_handler,
            NULL
        )
    );

    wifi_config_t config = {
        .sta = {
            .ssid = WIFI_SSID,
            .password = WIFI_PASSWORD,

            .threshold.authmode =
                WIFI_AUTH_WPA2_PSK,

            .pmf_cfg = {
                .capable = true,
                .required = false
            }
        }
    };

    ESP_ERROR_CHECK(
        esp_wifi_set_storage(WIFI_STORAGE_RAM)
    );

    ESP_ERROR_CHECK(
        esp_wifi_set_mode(WIFI_MODE_STA)
    );

    ESP_ERROR_CHECK(
        esp_wifi_set_config(
            WIFI_IF_STA,
            &config
        )
    );

    const esp_timer_create_args_t timer_args = {
        .callback = reconnect_callback,
        .name = "wifi_reconnect"
    };

    ESP_ERROR_CHECK(
        esp_timer_create(
            &timer_args,
            &reconnect_timer
        )
    );

    ESP_ERROR_CHECK(esp_wifi_start());

    ESP_ERROR_CHECK(
        esp_wifi_set_ps(WIFI_PS_NONE)
    );

    ESP_LOGI(TAG,
        "Wi-Fi modem power saving disabled");

    ESP_LOGI(TAG, "Wi-Fi initialization completed");

    return ESP_OK;
}


/* =====================================================
 * CONNECTION SYNCHRONIZATION
 * ===================================================== */

bool wifi_manager_wait_connected(
    unsigned int timeout_ms
)
{
    if (wifi_events == NULL) {
        return false;
    }

    EventBits_t bits = xEventGroupWaitBits(
        wifi_events,
        WIFI_CONNECTED_BIT,
        pdFALSE,
        pdTRUE,
        pdMS_TO_TICKS(timeout_ms)
    );

    return (bits & WIFI_CONNECTED_BIT) != 0;
}


bool wifi_manager_is_connected(void)
{
    if (wifi_events == NULL) {
        return false;
    }

    return (
        xEventGroupGetBits(wifi_events) &
        WIFI_CONNECTED_BIT
    ) != 0;
}


/* =====================================================
 * NETWORK DIAGNOSTICS
 * ===================================================== */

void wifi_manager_print_status(void)
{
    if (!wifi_manager_is_connected()) {

        ESP_LOGW(TAG, "Network unavailable");
        return;
    }

    esp_netif_ip_info_t ip_info;
    wifi_ap_record_t ap_info;
    uint8_t mac[6];

    printf("\n=== WIFI NETWORK STATUS ===\n");

    if (esp_netif_get_ip_info(
            station_netif,
            &ip_info
        ) == ESP_OK) {

        printf("IP address: " IPSTR "\n",
               IP2STR(&ip_info.ip));

        printf("Subnet mask: " IPSTR "\n",
               IP2STR(&ip_info.netmask));

        printf("Gateway: " IPSTR "\n",
               IP2STR(&ip_info.gw));
    }

    if (esp_wifi_sta_get_ap_info(
            &ap_info
        ) == ESP_OK) {

        printf("SSID: %.32s\n",
               (char *)ap_info.ssid);

        printf("RSSI: %d dBm\n",
               ap_info.rssi);

        printf("Channel: %u\n",
               (unsigned int)ap_info.primary);
    }

    if (esp_wifi_get_mac(
            WIFI_IF_STA,
            mac
        ) == ESP_OK) {

        printf(
            "MAC: %02X:%02X:%02X:%02X:%02X:%02X\n",
            mac[0], mac[1], mac[2],
            mac[3], mac[4], mac[5]
        );
    }
}
