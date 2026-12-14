#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "sb_hal.h"
#include "sb_types.h"

typedef struct {
    sb_rgb_mode_t  mode;
    sb_rgb_color_t color;
    uint8_t        led_count;       /* 1..SB_MAX_RGB_LEDS */
    uint8_t        brightness;      /* 0..255 */
    bool           camp_allowed;
} sb_rgb_zone_cfg_t;

typedef struct {
    sb_rgb_zone_cfg_t cfg[SB_NUM_RGB_ZONES];
    uint8_t           fade_level[SB_NUM_RGB_ZONES]; /* 0..255 current fade envelope */
    uint32_t          last_update_ms;
    uint32_t          last_tx_ms[SB_NUM_RGB_ZONES];
    sb_rgb_color_t    last_tx_px[SB_NUM_RGB_ZONES];
    uint8_t           last_tx_count[SB_NUM_RGB_ZONES];
    bool              tx_valid[SB_NUM_RGB_ZONES];
    sb_rgb_color_t    pixels[SB_NUM_RGB_ZONES][SB_MAX_RGB_LEDS];
} sb_rgb_ctx_t;

void sb_rgb_init(sb_rgb_ctx_t *ctx);
void sb_rgb_set_zone_cfg(sb_rgb_ctx_t *ctx, int zone, const sb_rgb_zone_cfg_t *cfg);
void sb_rgb_step(sb_rgb_ctx_t *ctx, const sb_hal_t *hal,
                 sb_power_state_t pwr_state, sb_thermal_state_t thermal_state,
                 const sb_can_state_t *can, uint32_t now_ms);
void sb_rgb_all_off(sb_rgb_ctx_t *ctx, const sb_hal_t *hal);
