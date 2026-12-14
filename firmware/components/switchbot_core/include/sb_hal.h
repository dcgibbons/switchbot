#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "sb_types.h"

typedef struct {
    void     *ctx;
    uint32_t (*now_ms)(void *ctx);
    void     (*gpio_write)(void *ctx, int pin, int level);
    int      (*adc_read_mv)(void *ctx, int gpio);
    int16_t  (*read_die_temp_c10)(void *ctx);
    bool     (*can_rx)(void *ctx, sb_can_frame_t *out);
    void     (*rgb_write)(void *ctx, int zone, const sb_rgb_color_t *pixels, size_t count);
    void     (*enter_deep_sleep)(void *ctx, bool wake_ign_high, bool wake_can_rx_low);

    /* Optional persistent config storage (NVS on ESP32-S3, memory/file on host sim) */
    bool     (*storage_read)(void *ctx, void *buf, size_t max_len, size_t *out_len);
    bool     (*storage_write)(void *ctx, const void *buf, size_t len);
    bool     (*storage_erase)(void *ctx);
} sb_hal_t;
