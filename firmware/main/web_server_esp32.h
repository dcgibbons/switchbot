#pragma once

#include <stdbool.h>
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "sb_app.h"

void sb_web_server_start(sb_app_t *app, SemaphoreHandle_t mutex);
void sb_web_server_begin_shutdown(void);
void sb_web_server_stop(void);
bool sb_web_server_ota_active(void);
