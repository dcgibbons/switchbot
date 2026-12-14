#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include "esp_event.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_ota_ops.h"
#include "esp_timer.h"
#include "nvs_flash.h"

#include "ble_gatt_esp32.h"
#include "console_esp32.h"
#include "hal_esp32s3.h"
#include "sb_app.h"
#include "web_server_esp32.h"
#include "wifi_ap_esp32.h"

static const char *TAG = "switchbot";

void app_main(void) {
    esp_err_t ret = nvs_flash_init();
    if (ret == ESP_ERR_NVS_NO_FREE_PAGES || ret == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        nvs_flash_erase();
        nvs_flash_init();
    }

    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());

    SemaphoreHandle_t app_mutex = xSemaphoreCreateMutex();
    sb_hal_t hal;
    sb_hal_esp32s3_init(&hal, app_mutex);

    static sb_app_t app;
    sb_app_init(&app, &hal, true);

    sb_ble_gatt_init(&app, app_mutex);
    sb_wifi_ap_init(&app, app_mutex);
    if (app.wifi_cfg.ap_on_boot) {
        sb_wifi_ap_start(&app, app_mutex);
    }
    sb_console_start(&app, app_mutex);

    const esp_partition_t *running = esp_ota_get_running_partition();
    esp_ota_img_states_t ota_state = ESP_OTA_IMG_UNDEFINED;
    bool ota_verify_pending = (running != NULL &&
                               esp_ota_get_state_partition(running, &ota_state) == ESP_OK &&
                               ota_state == ESP_OTA_IMG_PENDING_VERIFY);

    ESP_LOGI(TAG, "SwitchBot v1.0 Rev C booted (CAN 125kbps, 10x SmartFET, 8x Inputs, BLE + SoftAP)");

    uint32_t last_ble_notify_ms = 0;
    while (1) {
        uint32_t now_ms = (uint32_t)(esp_timer_get_time() / 1000ULL);

        xSemaphoreTake(app_mutex, portMAX_DELAY);
        app.power.sleep_inhibited = sb_web_server_ota_active() || ota_verify_pending;
        sb_ble_gatt_sync_passkey(app.wifi_cfg.ble_passkey);
        sb_app_tick(&app);
        xSemaphoreGive(app_mutex);

        /* Defer OTA rollback confirmation until 5s of stable loop + radio operation */
        if (ota_verify_pending && now_ms >= 5000U) {
            if (esp_ota_mark_app_valid_cancel_rollback() == ESP_OK) {
                ESP_LOGI(TAG, "OTA image verified after 5s soak; rollback canceled");
            }
            ota_verify_pending = false;
        }

        sb_wifi_ap_poll();
        if ((uint32_t)(now_ms - last_ble_notify_ms) >= 500U) {
            last_ble_notify_ms = now_ms;
            sb_ble_gatt_notify_status();
        }

        vTaskDelay(pdMS_TO_TICKS(10)); /* 100 Hz control loop */
    }
}
