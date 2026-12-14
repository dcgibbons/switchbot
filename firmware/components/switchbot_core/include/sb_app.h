#pragma once

#include "sb_can_jk.h"
#include "sb_hal.h"
#include "sb_inputs.h"
#include "sb_outputs.h"
#include "sb_power.h"
#include "sb_rgb.h"
#include "sb_rules.h"
#include "sb_types.h"

typedef struct {
    const sb_hal_t  *hal;
    sb_inputs_ctx_t  inputs;
    sb_can_jk_ctx_t  can;
    sb_power_ctx_t   power;
    sb_outputs_ctx_t outputs;
    sb_rules_ctx_t   rules;
    sb_rgb_ctx_t     rgb;
    sb_wifi_cfg_t    wifi_cfg;
    bool             config_dirty;
    uint32_t         save_count;
    uint32_t         last_hb_toggle_ms;
    bool             hb_led_on;
} sb_app_t;

void sb_app_init(sb_app_t *app, const sb_hal_t *hal, bool load_jk_defaults);
void sb_app_tick(sb_app_t *app);
void sb_app_set_manual_output(sb_app_t *app, uint8_t ch, bool override_on, bool on);
void sb_app_get_telemetry(const sb_app_t *app, sb_telemetry_t *out);
