#include "wifi_ap_esp32.h"
#include "web_server_esp32.h"

#include <string.h>
#include "esp_event.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_timer.h"
#include "esp_wifi.h"

static const char *TAG = "sb_wifi";

static sb_app_t         *s_app = NULL;
static SemaphoreHandle_t s_app_mutex = NULL;
static SemaphoreHandle_t s_wifi_mutex = NULL;
static esp_netif_t      *s_ap_netif = NULL;
static bool              s_wifi_inited = false;
static bool              s_ap_running = false;
static uint32_t          s_sta_count = 0;
static uint32_t          s_last_activity_ms = 0;
static volatile int      s_pending_req = 0; /* 1=start, -1=stop */

static void ensure_wifi_mutex(void) {
    if (s_wifi_mutex == NULL) {
        s_wifi_mutex = xSemaphoreCreateMutex();
    }
}

static void wifi_event_handler(void *arg, esp_event_base_t base, int32_t id, void *data) {
    (void)arg;
    (void)data;
    if (base != WIFI_EVENT) {
        return;
    }
    uint32_t now = (uint32_t)(esp_timer_get_time() / 1000ULL);
    if (s_wifi_mutex && xSemaphoreTake(s_wifi_mutex, pdMS_TO_TICKS(50)) == pdTRUE) {
        if (id == WIFI_EVENT_AP_STACONNECTED) {
            s_sta_count++;
            s_last_activity_ms = now;
            ESP_LOGI(TAG, "Station connected (count=%u)", (unsigned)s_sta_count);
        } else if (id == WIFI_EVENT_AP_STADISCONNECTED) {
            if (s_sta_count > 0) {
                s_sta_count--;
            }
            s_last_activity_ms = now;
            ESP_LOGI(TAG, "Station disconnected (count=%u)", (unsigned)s_sta_count);
        }
        xSemaphoreGive(s_wifi_mutex);
    }
}

void sb_wifi_ap_touch(uint32_t now_ms) {
    if (s_wifi_mutex && xSemaphoreTake(s_wifi_mutex, pdMS_TO_TICKS(20)) == pdTRUE) {
        s_last_activity_ms = now_ms;
        xSemaphoreGive(s_wifi_mutex);
    } else {
        s_last_activity_ms = now_ms;
    }
}

void sb_wifi_ap_request(bool enable) {
    s_pending_req = enable ? 1 : -1;
}

bool sb_wifi_ap_is_running(void) {
    return s_ap_running;
}

void sb_wifi_ap_init(sb_app_t *app, SemaphoreHandle_t mutex) {
    if (app == NULL) {
        return;
    }
    ensure_wifi_mutex();
    if (s_wifi_mutex != NULL && xSemaphoreTake(s_wifi_mutex, portMAX_DELAY) == pdTRUE) {
        s_app       = app;
        s_app_mutex = mutex;
        xSemaphoreGive(s_wifi_mutex);
    } else {
        s_app       = app;
        s_app_mutex = mutex;
    }
}

void sb_wifi_ap_start(sb_app_t *app, SemaphoreHandle_t mutex) {
    if (app == NULL) {
        return;
    }
    ensure_wifi_mutex();
    if (s_wifi_mutex == NULL) {
        return;
    }

    sb_wifi_cfg_t cfg_copy;
    memset(&cfg_copy, 0, sizeof(cfg_copy));
    if (mutex != NULL && xSemaphoreTake(mutex, pdMS_TO_TICKS(200)) == pdTRUE) {
        cfg_copy = app->wifi_cfg;
        xSemaphoreGive(mutex);
    } else {
        cfg_copy = app->wifi_cfg;
    }

    xSemaphoreTake(s_wifi_mutex, portMAX_DELAY);
    s_app       = app;
    s_app_mutex = mutex;
    s_last_activity_ms = (uint32_t)(esp_timer_get_time() / 1000ULL);

    if (s_ap_running) {
        xSemaphoreGive(s_wifi_mutex);
        return;
    }

    if (!s_wifi_inited) {
        s_ap_netif = esp_netif_create_default_wifi_ap();
        wifi_init_config_t init_cfg = WIFI_INIT_CONFIG_DEFAULT();
        if (esp_wifi_init(&init_cfg) == ESP_OK &&
            esp_event_handler_instance_register(
                WIFI_EVENT, ESP_EVENT_ANY_ID, &wifi_event_handler, NULL, NULL) == ESP_OK) {
            s_wifi_inited = true;
        } else {
            ESP_LOGE(TAG, "Failed to init esp_wifi");
            xSemaphoreGive(s_wifi_mutex);
            return;
        }
    }

    wifi_config_t wcfg;
    memset(&wcfg, 0, sizeof(wcfg));
    size_t ssid_len = strnlen(cfg_copy.ap_ssid, sizeof(cfg_copy.ap_ssid));
    size_t pass_len = strnlen(cfg_copy.ap_pass, sizeof(cfg_copy.ap_pass));
    if (ssid_len > sizeof(wcfg.ap.ssid)) {
        ssid_len = sizeof(wcfg.ap.ssid);
    }
    if (pass_len > sizeof(wcfg.ap.password)) {
        pass_len = sizeof(wcfg.ap.password);
    }
    if (ssid_len == 0) {
        const char *fallback = "SwitchBot-RevC";
        ssid_len = strlen(fallback);
        memcpy(wcfg.ap.ssid, fallback, ssid_len);
    } else {
        memcpy(wcfg.ap.ssid, cfg_copy.ap_ssid, ssid_len);
    }
    wcfg.ap.ssid_len       = (uint8_t)ssid_len;
    wcfg.ap.channel        = 6;
    wcfg.ap.max_connection = 4;
    if (pass_len >= 8) {
        memcpy(wcfg.ap.password, cfg_copy.ap_pass, pass_len);
        wcfg.ap.authmode = WIFI_AUTH_WPA2_PSK;
    } else {
        wcfg.ap.authmode = WIFI_AUTH_OPEN;
    }

    if (esp_wifi_set_mode(WIFI_MODE_AP) == ESP_OK &&
        esp_wifi_set_config(WIFI_IF_AP, &wcfg) == ESP_OK &&
        esp_wifi_start() == ESP_OK) {
        s_sta_count  = 0;
        s_ap_running = true;
        sb_web_server_start(app, mutex);
        ESP_LOGI(TAG, "SoftAP '%.*s' started at 192.168.4.1 (idle timeout=%u min)",
                 (int)ssid_len, (const char *)wcfg.ap.ssid, (unsigned)cfg_copy.idle_timeout_min);
    } else {
        ESP_LOGE(TAG, "Failed to start SoftAP");
    }
    xSemaphoreGive(s_wifi_mutex);
}

void sb_wifi_ap_stop(void) {
    ensure_wifi_mutex();
    if (s_wifi_mutex == NULL) {
        return;
    }
    xSemaphoreTake(s_wifi_mutex, portMAX_DELAY);
    if (s_ap_running) {
        sb_web_server_stop();
        esp_wifi_stop();
        s_sta_count  = 0;
        s_ap_running = false;
        ESP_LOGI(TAG, "SoftAP stopped");
    }
    xSemaphoreGive(s_wifi_mutex);
}

void sb_wifi_ap_poll(void) {
    int req = s_pending_req;
    if (req != 0) {
        s_pending_req = 0;
        if (req > 0 && s_app != NULL) {
            sb_wifi_ap_start(s_app, s_app_mutex);
        } else if (req < 0) {
            sb_wifi_ap_stop();
        }
    }

    if (!s_ap_running || s_app == NULL || s_wifi_mutex == NULL) {
        return;
    }

    uint16_t timeout_min = 10;
    if (s_app_mutex != NULL && xSemaphoreTake(s_app_mutex, pdMS_TO_TICKS(10)) == pdTRUE) {
        timeout_min = s_app->wifi_cfg.idle_timeout_min;
        xSemaphoreGive(s_app_mutex);
    }
    if (timeout_min == 0) {
        return;
    }

    uint32_t sta_cnt = 0;
    uint32_t last_ms = 0;
    if (xSemaphoreTake(s_wifi_mutex, pdMS_TO_TICKS(10)) == pdTRUE) {
        sta_cnt = s_sta_count;
        last_ms = s_last_activity_ms;
        xSemaphoreGive(s_wifi_mutex);
    } else {
        return;
    }

    if (sta_cnt > 0) {
        return;
    }

    uint32_t now_ms     = (uint32_t)(esp_timer_get_time() / 1000ULL);
    uint32_t timeout_ms = (uint32_t)timeout_min * 60000U;
    if ((int32_t)(now_ms - last_ms) >= (int32_t)timeout_ms) {
        ESP_LOGI(TAG, "SoftAP idle timeout (%u min, 0 clients); stopping Wi-Fi AP",
                 (unsigned)timeout_min);
        sb_wifi_ap_stop();
    }
}
