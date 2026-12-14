#include "web_server_esp32.h"
#include "wifi_ap_esp32.h"
#include "sb_api.h"
#include "sb_storage.h"

#include <string.h>
#include "freertos/task.h"
#include "esp_http_server.h"
#include "esp_log.h"
#include "esp_ota_ops.h"
#include "esp_system.h"
#include "esp_timer.h"

static const char *TAG = "sb_web";

extern const uint8_t index_html_start[] asm("_binary_index_html_start");
extern const uint8_t index_html_end[]   asm("_binary_index_html_end");

static httpd_handle_t    s_srv = NULL;
static sb_app_t         *s_app = NULL;
static SemaphoreHandle_t s_mutex = NULL;
static volatile bool     s_shutting_down = false;
static volatile bool     s_ota_active = false;
static char              s_json[8192];

static void touch_activity(void) {
    sb_wifi_ap_touch((uint32_t)(esp_timer_get_time() / 1000ULL));
}

static bool lock_app(httpd_req_t *req) {
    if (s_shutting_down || s_mutex == NULL) {
        httpd_resp_set_status(req, "503 Service Unavailable");
        httpd_resp_sendstr(req, "{\"ok\":false,\"error\":\"shutting down\"}");
        return false;
    }
    if (xSemaphoreTake(s_mutex, pdMS_TO_TICKS(100)) != pdTRUE) {
        httpd_resp_set_status(req, "503 Service Unavailable");
        httpd_resp_sendstr(req, "{\"ok\":false,\"error\":\"busy\"}");
        return false;
    }
    if (s_shutting_down) {
        xSemaphoreGive(s_mutex);
        httpd_resp_set_status(req, "503 Service Unavailable");
        httpd_resp_sendstr(req, "{\"ok\":false,\"error\":\"shutting down\"}");
        return false;
    }
    return true;
}

static void unlock_app(void) {
    if (s_mutex != NULL) {
        xSemaphoreGive(s_mutex);
    }
}

static esp_err_t read_body(httpd_req_t *req, char *buf, size_t cap) {
    size_t len = req->content_len;
    if (len >= cap) {
        httpd_resp_send_err(req, HTTPD_400_BAD_REQUEST, "Body too large");
        return ESP_FAIL;
    }
    size_t got = 0;
    int timeouts = 0;
    while (got < len) {
        int r = httpd_req_recv(req, buf + got, len - got);
        if (r == HTTPD_SOCK_ERR_TIMEOUT) {
            if (++timeouts > 3 || s_shutting_down) {
                return ESP_FAIL;
            }
            continue;
        }
        if (r <= 0) {
            return ESP_FAIL;
        }
        got += (size_t)r;
    }
    buf[got] = '\0';
    return ESP_OK;
}

static esp_err_t get_root_handler(httpd_req_t *req) {
    touch_activity();
    size_t len = (size_t)(index_html_end - index_html_start);
    if (len > 0 && index_html_start[len - 1] == '\0') {
        len--; /* Strip trailing NUL appended by EMBED_TXTFILES */
    }
    httpd_resp_set_type(req, "text/html; charset=utf-8");
    return httpd_resp_send(req, (const char *)index_html_start, (ssize_t)len);
}

static esp_err_t get_status_handler(httpd_req_t *req) {
    touch_activity();
    if (!lock_app(req)) return ESP_OK;
    size_t n = sb_api_status_json(s_app, false, false, s_json, sizeof(s_json));
    unlock_app();
    httpd_resp_set_type(req, "application/json");
    return httpd_resp_send(req, s_json, (ssize_t)n);
}

static esp_err_t get_rules_handler(httpd_req_t *req) {
    touch_activity();
    if (!lock_app(req)) return ESP_OK;
    size_t n = sb_api_rules_json(s_app, s_json, sizeof(s_json));
    unlock_app();
    httpd_resp_set_type(req, "application/json");
    return httpd_resp_send(req, s_json, (ssize_t)n);
}

static esp_err_t get_can_log_handler(httpd_req_t *req) {
    touch_activity();
    if (!lock_app(req)) return ESP_OK;
    size_t n = sb_api_can_log_json(s_app, s_json, sizeof(s_json));
    unlock_app();
    httpd_resp_set_type(req, "application/json");
    return httpd_resp_send(req, s_json, (ssize_t)n);
}

static esp_err_t post_cmd_handler(httpd_req_t *req, bool (*fn)(sb_app_t *, const char *)) {
    touch_activity();
    char body[1024];
    if (read_body(req, body, sizeof(body)) != ESP_OK) {
        return ESP_FAIL;
    }
    if (!lock_app(req)) return ESP_OK;
    bool ok = fn(s_app, body);
    unlock_app();
    httpd_resp_set_type(req, "application/json");
    if (!ok) {
        httpd_resp_set_status(req, "400 Bad Request");
        return httpd_resp_sendstr(req, "{\"ok\":false}");
    }
    return httpd_resp_sendstr(req, "{\"ok\":true}");
}

static esp_err_t post_output_handler(httpd_req_t *req)      { return post_cmd_handler(req, sb_api_handle_output_cmd); }
static esp_err_t post_input_handler(httpd_req_t *req)       { return post_cmd_handler(req, sb_api_handle_input_cmd); }
static esp_err_t post_rgb_handler(httpd_req_t *req)         { return post_cmd_handler(req, sb_api_handle_rgb_cmd); }
static esp_err_t post_power_handler(httpd_req_t *req)       { return post_cmd_handler(req, sb_api_handle_power_cmd); }
static esp_err_t post_rule_handler(httpd_req_t *req)        { return post_cmd_handler(req, sb_api_handle_rule_cmd); }
static esp_err_t post_can_profile_handler(httpd_req_t *req) { return post_cmd_handler(req, sb_api_handle_can_profile_cmd); }
static esp_err_t post_wifi_handler(httpd_req_t *req)        { return post_cmd_handler(req, sb_api_handle_wifi_cmd); }

static esp_err_t post_save_handler(httpd_req_t *req) {
    touch_activity();
    if (!lock_app(req)) return ESP_OK;
    bool ok = sb_storage_save(s_app);
    unlock_app();
    httpd_resp_set_type(req, "application/json");
    if (!ok) {
        httpd_resp_set_status(req, "500 Internal Server Error");
        return httpd_resp_sendstr(req, "{\"ok\":false}");
    }
    return httpd_resp_sendstr(req, "{\"ok\":true}");
}

static esp_err_t post_reset_handler(httpd_req_t *req) {
    touch_activity();
    if (!lock_app(req)) return ESP_OK;
    bool ok = sb_storage_factory_reset(s_app, true);
    unlock_app();
    httpd_resp_set_type(req, "application/json");
    if (!ok) {
        httpd_resp_set_status(req, "500 Internal Server Error");
        return httpd_resp_sendstr(req, "{\"ok\":false}");
    }
    return httpd_resp_sendstr(req, "{\"ok\":true}");
}

static esp_err_t post_ota_handler(httpd_req_t *req) {
    touch_activity();
    const esp_partition_t *update_part = esp_ota_get_next_update_partition(NULL);
    if (update_part == NULL || req->content_len == 0 || req->content_len > update_part->size) {
        httpd_resp_set_type(req, "application/json");
        httpd_resp_set_status(req, "400 Bad Request");
        return httpd_resp_sendstr(req, "{\"ok\":false,\"error\":\"Invalid OTA image size or partition\"}");
    }

    s_ota_active = true;
    esp_ota_handle_t ota_handle = 0;
    esp_err_t err = esp_ota_begin(update_part, OTA_WITH_SEQUENTIAL_WRITES, &ota_handle);
    if (err != ESP_OK) {
        s_ota_active = false;
        httpd_resp_set_type(req, "application/json");
        httpd_resp_set_status(req, "500 Internal Server Error");
        return httpd_resp_sendstr(req, "{\"ok\":false,\"error\":\"esp_ota_begin failed\"}");
    }

    char chunk[1024];
    size_t remaining = req->content_len;
    int timeouts = 0;
    while (remaining > 0) {
        if (s_shutting_down) {
            esp_ota_abort(ota_handle);
            s_ota_active = false;
            return ESP_FAIL;
        }
        size_t to_read = (remaining > sizeof(chunk)) ? sizeof(chunk) : remaining;
        int r = httpd_req_recv(req, chunk, to_read);
        if (r == HTTPD_SOCK_ERR_TIMEOUT) {
            if (++timeouts > 5) {
                esp_ota_abort(ota_handle);
                s_ota_active = false;
                httpd_resp_set_type(req, "application/json");
                httpd_resp_set_status(req, "408 Request Timeout");
                return httpd_resp_sendstr(req, "{\"ok\":false,\"error\":\"OTA upload timed out\"}");
            }
            continue;
        }
        if (r <= 0) {
            esp_ota_abort(ota_handle);
            s_ota_active = false;
            httpd_resp_set_type(req, "application/json");
            httpd_resp_set_status(req, "400 Bad Request");
            return httpd_resp_sendstr(req, "{\"ok\":false,\"error\":\"OTA receive aborted\"}");
        }
        timeouts = 0;
        touch_activity();
        if (esp_ota_write(ota_handle, chunk, (size_t)r) != ESP_OK) {
            esp_ota_abort(ota_handle);
            s_ota_active = false;
            httpd_resp_set_type(req, "application/json");
            httpd_resp_set_status(req, "500 Internal Server Error");
            return httpd_resp_sendstr(req, "{\"ok\":false,\"error\":\"esp_ota_write failed\"}");
        }
        remaining -= (size_t)r;
    }

    if (esp_ota_end(ota_handle) != ESP_OK || esp_ota_set_boot_partition(update_part) != ESP_OK) {
        s_ota_active = false;
        httpd_resp_set_type(req, "application/json");
        httpd_resp_set_status(req, "400 Bad Request");
        return httpd_resp_sendstr(req, "{\"ok\":false,\"error\":\"OTA image verify failed\"}");
    }

    ESP_LOGI(TAG, "OTA update written (%u bytes); rebooting...", (unsigned)req->content_len);
    httpd_resp_set_type(req, "application/json");
    httpd_resp_sendstr(req, "{\"ok\":true,\"rebooting\":true}");
    vTaskDelay(pdMS_TO_TICKS(300));
    s_ota_active = false;
    esp_restart();
    return ESP_OK;
}

void sb_web_server_start(sb_app_t *app, SemaphoreHandle_t mutex) {
    if (s_srv != NULL) {
        return;
    }
    s_app           = app;
    s_mutex         = mutex;
    s_shutting_down = false;
    s_ota_active    = false;

    httpd_config_t cfg = HTTPD_DEFAULT_CONFIG();
    cfg.max_uri_handlers = 16;
    cfg.stack_size       = 8192;
    cfg.lru_purge_enable = true;
    if (httpd_start(&s_srv, &cfg) != ESP_OK) {
        ESP_LOGE(TAG, "Failed to start httpd");
        s_srv = NULL;
        return;
    }

    const httpd_uri_t uris[] = {
        { .uri = "/",                  .method = HTTP_GET,  .handler = get_root_handler },
        { .uri = "/api/status",        .method = HTTP_GET,  .handler = get_status_handler },
        { .uri = "/api/rules",         .method = HTTP_GET,  .handler = get_rules_handler },
        { .uri = "/api/can_log",       .method = HTTP_GET,  .handler = get_can_log_handler },
        { .uri = "/api/output",        .method = HTTP_POST, .handler = post_output_handler },
        { .uri = "/api/input",         .method = HTTP_POST, .handler = post_input_handler },
        { .uri = "/api/rgb",           .method = HTTP_POST, .handler = post_rgb_handler },
        { .uri = "/api/power",         .method = HTTP_POST, .handler = post_power_handler },
        { .uri = "/api/rule",          .method = HTTP_POST, .handler = post_rule_handler },
        { .uri = "/api/can_profile",   .method = HTTP_POST, .handler = post_can_profile_handler },
        { .uri = "/api/wifi",          .method = HTTP_POST, .handler = post_wifi_handler },
        { .uri = "/api/save",          .method = HTTP_POST, .handler = post_save_handler },
        { .uri = "/api/factory_reset", .method = HTTP_POST, .handler = post_reset_handler },
        { .uri = "/api/ota",           .method = HTTP_POST, .handler = post_ota_handler },
    };
    for (size_t i = 0; i < sizeof(uris) / sizeof(uris[0]); i++) {
        httpd_register_uri_handler(s_srv, &uris[i]);
    }
    ESP_LOGI(TAG, "SwitchBot Web UI server started");
}

void sb_web_server_begin_shutdown(void) {
    s_shutting_down = true;
}

void sb_web_server_stop(void) {
    s_shutting_down = true;
    if (s_srv != NULL) {
        httpd_stop(s_srv);
        s_srv = NULL;
        ESP_LOGI(TAG, "SwitchBot Web UI server stopped");
    }
}

bool sb_web_server_ota_active(void) {
    return s_ota_active;
}
