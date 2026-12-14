#pragma once
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "sb_hal.h"

void sb_hal_esp32s3_init(sb_hal_t *hal, SemaphoreHandle_t app_mutex);
