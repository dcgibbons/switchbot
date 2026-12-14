#include "sb_outputs.h"
#include "sb_pins.h"
#include <stdio.h>
#include <string.h>

void sb_outputs_init(sb_outputs_ctx_t *ctx) {
    memset(ctx, 0, sizeof(*ctx));
    for (uint8_t i = 0; i < SB_NUM_OUTPUTS; i++) {
        ctx->cfg[i].enabled      = true;
        ctx->cfg[i].camp_allowed = false;
        ctx->cfg[i].priority     = 1;
        snprintf(ctx->cfg[i].name, SB_NAME_LEN, "Aux %u", (unsigned)(i + 1));
    }
}

void sb_outputs_set_cfg(sb_outputs_ctx_t *ctx, uint8_t ch, const sb_output_cfg_t *cfg) {
    if (ch < SB_NUM_OUTPUTS && cfg != NULL) {
        char prev_name[SB_NAME_LEN];
        memcpy(prev_name, ctx->cfg[ch].name, SB_NAME_LEN);
        ctx->cfg[ch] = *cfg;
        if (cfg->name[0] == '\0') {
            memcpy(ctx->cfg[ch].name, prev_name, SB_NAME_LEN);
        }
        ctx->cfg[ch].name[SB_NAME_LEN - 1] = '\0';
    }
}

void sb_outputs_clear_requests(sb_outputs_ctx_t *ctx) {
    memset(ctx->requested_on, 0, sizeof(ctx->requested_on));
}

void sb_outputs_request_on(sb_outputs_ctx_t *ctx, uint8_t ch) {
    if (ch < SB_NUM_OUTPUTS) {
        ctx->requested_on[ch] = true;
    }
}

void sb_outputs_set_manual(sb_outputs_ctx_t *ctx, uint8_t ch, bool override_on, bool manual_state) {
    if (ch < SB_NUM_OUTPUTS) {
        ctx->manual_override[ch] = override_on;
        ctx->manual_on[ch]       = manual_state;
    }
}

void sb_outputs_apply(sb_outputs_ctx_t *ctx, const sb_hal_t *hal,
                      sb_power_state_t pwr_state, sb_thermal_state_t thermal_state) {
    for (uint8_t i = 0; i < SB_NUM_OUTPUTS; i++) {
        bool target = ctx->manual_override[i] ? ctx->manual_on[i] : ctx->requested_on[i];

        if (!ctx->cfg[i].enabled) {
            target = false;
        } else if (pwr_state == SB_PWR_SLEEP_PREP || pwr_state == SB_PWR_DEEP_SLEEP) {
            target = false;
        } else if (pwr_state == SB_PWR_CAMP_MODE && !ctx->cfg[i].camp_allowed) {
            target = false;
        } else if (thermal_state == SB_THERMAL_SHUTDOWN) {
            target = false;
        } else if (thermal_state == SB_THERMAL_SHED && ctx->cfg[i].priority < 2) {
            target = false;
        }

        ctx->applied_on[i] = target;
        hal->gpio_write(hal->ctx, SB_GPIO_OUT[i], target ? 1 : 0);
    }
}

void sb_outputs_all_off(sb_outputs_ctx_t *ctx, const sb_hal_t *hal) {
    for (uint8_t i = 0; i < SB_NUM_OUTPUTS; i++) {
        ctx->requested_on[i] = false;
        ctx->applied_on[i]   = false;
        hal->gpio_write(hal->ctx, SB_GPIO_OUT[i], 0);
    }
}
