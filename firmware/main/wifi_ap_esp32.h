#pragma once

#include <stdbool.h>
#include <stdint.h>
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "sb_app.h"

void sb_wifi_ap_init(sb_app_t *app, SemaphoreHandle_t mutex);
void sb_wifi_ap_start(sb_app_t *app, SemaphoreHandle_t mutex);
void sb_wifi_ap_stop(void);
void sb_wifi_ap_request(bool enable);
bool sb_wifi_ap_is_running(void);
void sb_wifi_ap_touch(uint32_t now_ms);
void sb_wifi_ap_poll(void);
