#pragma once

#include <stdbool.h>
#include <stdint.h>
#include "sb_hal.h"
#include "sb_types.h"

typedef struct {
    sb_input_polarity_t polarity;
    uint32_t            debounce_ms;    /* Default 30 ms */
    uint32_t            hold_ms;        /* Default 700 ms */
    char                name[SB_NAME_LEN];
} sb_input_cfg_t;

typedef struct {
    sb_input_level_t raw_level;
    sb_input_level_t candidate_level;
    sb_input_level_t debounced_level;
    uint32_t         candidate_since_ms;
    bool             active;
    bool             prev_active;
    bool             rising_edge;
    bool             falling_edge;
    bool             toggle_state;
    bool             hold_active;
    uint32_t         active_since_ms;
    int              last_mv;
} sb_input_ch_state_t;

typedef struct {
    sb_input_cfg_t      cfg[SB_NUM_INPUTS];
    sb_input_ch_state_t ch[SB_NUM_INPUTS];
} sb_inputs_ctx_t;

void sb_inputs_init(sb_inputs_ctx_t *ctx);
void sb_inputs_set_cfg(sb_inputs_ctx_t *ctx, uint8_t ch, const sb_input_cfg_t *cfg);
sb_input_level_t sb_inputs_classify_mv(int mv, sb_input_level_t prev_level);
void sb_inputs_scan(sb_inputs_ctx_t *ctx, const sb_hal_t *hal, uint32_t now_ms);
