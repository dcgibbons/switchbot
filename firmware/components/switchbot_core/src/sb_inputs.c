#include "sb_inputs.h"
#include <stdio.h>
#include <string.h>

void sb_inputs_init(sb_inputs_ctx_t *ctx) {
    memset(ctx, 0, sizeof(*ctx));
    for (uint8_t i = 0; i < SB_NUM_INPUTS; i++) {
        ctx->cfg[i].polarity    = SB_ACTIVE_GND; /* Alpine KAC-001 / chassis GND default */
        ctx->cfg[i].debounce_ms = 30;
        ctx->cfg[i].hold_ms     = 700;
        snprintf(ctx->cfg[i].name, SB_NAME_LEN, "IN %u", (unsigned)(i + 1));
    }
}

void sb_inputs_set_cfg(sb_inputs_ctx_t *ctx, uint8_t ch, const sb_input_cfg_t *cfg) {
    if (ch < SB_NUM_INPUTS && cfg != NULL) {
        char prev_name[SB_NAME_LEN];
        memcpy(prev_name, ctx->cfg[ch].name, SB_NAME_LEN);
        ctx->cfg[ch] = *cfg;
        if (cfg->name[0] == '\0') {
            memcpy(ctx->cfg[ch].name, prev_name, SB_NAME_LEN);
        }
        ctx->cfg[ch].name[SB_NAME_LEN - 1] = '\0';
    }
}

sb_input_level_t sb_inputs_classify_mv(int mv, sb_input_level_t prev_level) {
    if (mv < SB_IN_GND_ENTER_MV) {
        return SB_IN_GND;
    }
    if (prev_level == SB_IN_GND && mv <= SB_IN_GND_EXIT_MV) {
        return SB_IN_GND;
    }

    if (mv >= SB_IN_12V_ENTER_MV) {
        return SB_IN_HIGH_12V;
    }
    if (prev_level == SB_IN_HIGH_12V && mv >= SB_IN_12V_EXIT_MV) {
        return SB_IN_HIGH_12V;
    }

    if (mv >= SB_IN_5V_ENTER_LOW_MV) {
        return SB_IN_HIGH_5V;
    }
    if (prev_level == SB_IN_HIGH_5V && mv >= SB_IN_5V_EXIT_LOW_MV) {
        return SB_IN_HIGH_5V;
    }

    return SB_IN_OPEN;
}

static bool level_is_active(sb_input_level_t lvl, sb_input_polarity_t pol) {
    switch (pol) {
    case SB_ACTIVE_GND:      return lvl == SB_IN_GND;
    case SB_ACTIVE_12V:      return lvl == SB_IN_HIGH_12V;
    case SB_ACTIVE_5V:       return lvl == SB_IN_HIGH_5V;
    case SB_ACTIVE_ANY_HIGH: return lvl == SB_IN_HIGH_5V || lvl == SB_IN_HIGH_12V;
    }
    return false;
}

void sb_inputs_scan(sb_inputs_ctx_t *ctx, const sb_hal_t *hal, uint32_t now_ms) {
    for (uint8_t i = 0; i < SB_NUM_INPUTS; i++) {
        hal->gpio_write(hal->ctx, SB_GPIO_MUX_S0, (i >> 0) & 1);
        hal->gpio_write(hal->ctx, SB_GPIO_MUX_S1, (i >> 1) & 1);
        hal->gpio_write(hal->ctx, SB_GPIO_MUX_S2, (i >> 2) & 1);

        int mv = hal->adc_read_mv(hal->ctx, SB_GPIO_MUX_COM);
        sb_input_ch_state_t *s = &ctx->ch[i];
        const sb_input_cfg_t *c = &ctx->cfg[i];

        s->last_mv = mv;
        s->raw_level = sb_inputs_classify_mv(mv, s->raw_level);

        if (s->raw_level != s->candidate_level) {
            s->candidate_level = s->raw_level;
            s->candidate_since_ms = now_ms;
        }

        if ((uint32_t)(now_ms - s->candidate_since_ms) >= c->debounce_ms) {
            s->debounced_level = s->candidate_level;
        }

        s->prev_active = s->active;
        s->active = level_is_active(s->debounced_level, c->polarity);
        s->rising_edge  = (s->active && !s->prev_active);
        s->falling_edge = (!s->active && s->prev_active);

        if (s->rising_edge) {
            s->toggle_state = !s->toggle_state;
            s->active_since_ms = now_ms;
        }
        if (s->active) {
            s->hold_active = ((uint32_t)(now_ms - s->active_since_ms) >= c->hold_ms);
        } else {
            s->hold_active = false;
        }
    }
}
