#pragma once

#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "sb_app.h"

void sb_ble_gatt_init(sb_app_t *app, SemaphoreHandle_t mutex);
void sb_ble_gatt_notify_status(void);
void sb_ble_gatt_begin_shutdown(void);
void sb_ble_gatt_sync_passkey(uint32_t passkey);
void sb_ble_gatt_stop(void);
