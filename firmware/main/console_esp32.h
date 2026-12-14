#pragma once

#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "sb_app.h"

void sb_console_start(sb_app_t *app, SemaphoreHandle_t mutex);
void sb_console_begin_shutdown(void);
