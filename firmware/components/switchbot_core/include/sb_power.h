#pragma once

#include <stdbool.h>
#include <stdint.h>
#include "sb_hal.h"
#include "sb_types.h"

typedef struct {
    sb_power_cfg_t     cfg;
    sb_power_state_t   state;
    sb_thermal_state_t thermal;
    uint16_t           vbatt_mv;
    bool               ign_on;
    bool               ign_candidate;
    uint32_t           ign_candidate_since_ms;
    bool               lvc_tripped;
    bool               bias_enabled;
    bool               can_enabled;
    bool               tja1055_pwon_cleared;
    bool               sleep_inhibited;   /* True during active OTA transfer */
    int16_t            die_temp_c10;
    uint32_t           state_entered_ms;
    uint32_t           camp_deadline_ms;
    uint32_t           camp_remaining_ms;
    uint32_t           below_lvc_since_ms;
    bool               below_lvc_timing;
    bool               crank_blank_active;
    bool               crank_dip_blanked;
    uint32_t           crank_started_ms;
} sb_power_ctx_t;

void sb_power_default_cfg(sb_power_cfg_t *cfg);
void sb_power_init(sb_power_ctx_t *ctx, const sb_hal_t *hal, const sb_power_cfg_t *cfg_opt);
void sb_power_set_cfg(sb_power_ctx_t *ctx, const sb_power_cfg_t *cfg);
void sb_power_step(sb_power_ctx_t *ctx, const sb_hal_t *hal, bool can_bus_active, uint32_t now_ms);
void sb_power_prepare_and_sleep(sb_power_ctx_t *ctx, const sb_hal_t *hal);
