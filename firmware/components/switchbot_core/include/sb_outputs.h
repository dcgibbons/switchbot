#pragma once

#include <stdbool.h>
#include <stdint.h>
#include "sb_hal.h"
#include "sb_types.h"

typedef struct {
    sb_output_cfg_t cfg[SB_NUM_OUTPUTS];
    bool            requested_on[SB_NUM_OUTPUTS];
    bool            applied_on[SB_NUM_OUTPUTS];
    bool            manual_override[SB_NUM_OUTPUTS];
    bool            manual_on[SB_NUM_OUTPUTS];
} sb_outputs_ctx_t;

void sb_outputs_init(sb_outputs_ctx_t *ctx);
void sb_outputs_set_cfg(sb_outputs_ctx_t *ctx, uint8_t ch, const sb_output_cfg_t *cfg);
void sb_outputs_clear_requests(sb_outputs_ctx_t *ctx);
void sb_outputs_request_on(sb_outputs_ctx_t *ctx, uint8_t ch);
void sb_outputs_set_manual(sb_outputs_ctx_t *ctx, uint8_t ch, bool override_on, bool manual_state);
void sb_outputs_apply(sb_outputs_ctx_t *ctx, const sb_hal_t *hal,
                      sb_power_state_t pwr_state, sb_thermal_state_t thermal_state);
void sb_outputs_all_off(sb_outputs_ctx_t *ctx, const sb_hal_t *hal);
