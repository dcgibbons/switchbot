#pragma once

#include <stdbool.h>
#include <stdint.h>
#include "sb_hal.h"
#include "sb_types.h"

typedef struct {
    uint32_t id;
    uint8_t  byte_idx;      /* 0..7 */
    uint8_t  mask;          /* bitmask for boolean, or full mask before shift for dimmer */
    uint8_t  shift;
    bool     invert;
} sb_can_bit_sig_t;

/* Table-driven Jeep Wrangler JK (2007-2018) 125 kbps CAN-IHS Signal Profile */
typedef struct {
    uint32_t         bus_timeout_ms;    /* Default 1500 ms */
    sb_can_bit_sig_t sig_ign_run;
    sb_can_bit_sig_t sig_ign_acc;
    sb_can_bit_sig_t sig_high_beam;
    sb_can_bit_sig_t sig_reverse;
    sb_can_bit_sig_t sig_park_brake;
    sb_can_bit_sig_t sig_door_driver;
    sb_can_bit_sig_t sig_door_pass;
    sb_can_bit_sig_t sig_door_rl;
    sb_can_bit_sig_t sig_door_rr;
    sb_can_bit_sig_t sig_door_tailgate;
    uint32_t         dimmer_id;
    uint8_t          dimmer_byte_idx;
    uint8_t          dimmer_max_raw;    /* Raw value mapped to 100% (e.g. 200 or 255) */
} sb_can_jk_profile_t;

typedef void (*sb_can_sniffer_cb_t)(void *user_ctx, const sb_can_frame_t *frame, uint32_t now_ms);

#define SB_CAN_LOG_CAP 24

typedef struct {
    uint32_t       ts_ms;
    sb_can_frame_t frame;
} sb_can_log_entry_t;

typedef struct {
    sb_can_jk_profile_t profile;
    sb_can_state_t      state;
    sb_can_sniffer_cb_t sniffer_cb;
    void               *sniffer_ctx;
    sb_can_log_entry_t  log[SB_CAN_LOG_CAP];
    size_t              log_head;
    size_t              log_count;
    uint32_t            ign_rx_ms;
    uint32_t            lights_rx_ms;
    uint32_t            gear_rx_ms;
    uint32_t            doors_rx_ms;
    bool                ign_seen;
    bool                lights_seen;
    bool                gear_seen;
    bool                doors_seen;
} sb_can_jk_ctx_t;

void sb_can_jk_default_profile(sb_can_jk_profile_t *out);
void sb_can_jk_init(sb_can_jk_ctx_t *ctx, const sb_can_jk_profile_t *profile_opt);
void sb_can_jk_set_sniffer(sb_can_jk_ctx_t *ctx, sb_can_sniffer_cb_t cb, void *user_ctx);
void sb_can_jk_process_frame(sb_can_jk_ctx_t *ctx, const sb_can_frame_t *frame, uint32_t now_ms);
void sb_can_jk_poll(sb_can_jk_ctx_t *ctx, const sb_hal_t *hal, uint32_t now_ms);
