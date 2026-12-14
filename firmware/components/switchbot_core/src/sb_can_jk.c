#include "sb_can_jk.h"
#include <string.h>

void sb_can_jk_default_profile(sb_can_jk_profile_t *out) {
    memset(out, 0, sizeof(*out));
    out->bus_timeout_ms = 1500;

    /* Jeep Wrangler JK (2007-2018) 125 kbps CAN-IHS default signal map */
    out->sig_ign_run       = (sb_can_bit_sig_t){ .id = 0x210, .byte_idx = 0, .mask = 0x01, .shift = 0, .invert = false };
    out->sig_ign_acc       = (sb_can_bit_sig_t){ .id = 0x210, .byte_idx = 0, .mask = 0x02, .shift = 1, .invert = false };
    out->sig_high_beam     = (sb_can_bit_sig_t){ .id = 0x208, .byte_idx = 0, .mask = 0x04, .shift = 2, .invert = false };
    out->sig_reverse       = (sb_can_bit_sig_t){ .id = 0x214, .byte_idx = 0, .mask = 0x10, .shift = 4, .invert = false };
    out->sig_park_brake    = (sb_can_bit_sig_t){ .id = 0x2FA, .byte_idx = 1, .mask = 0x01, .shift = 0, .invert = false };
    out->sig_door_driver   = (sb_can_bit_sig_t){ .id = 0x2FA, .byte_idx = 0, .mask = 0x01, .shift = 0, .invert = false };
    out->sig_door_pass     = (sb_can_bit_sig_t){ .id = 0x2FA, .byte_idx = 0, .mask = 0x02, .shift = 1, .invert = false };
    out->sig_door_rl       = (sb_can_bit_sig_t){ .id = 0x2FA, .byte_idx = 0, .mask = 0x04, .shift = 2, .invert = false };
    out->sig_door_rr       = (sb_can_bit_sig_t){ .id = 0x2FA, .byte_idx = 0, .mask = 0x08, .shift = 3, .invert = false };
    out->sig_door_tailgate = (sb_can_bit_sig_t){ .id = 0x2FA, .byte_idx = 0, .mask = 0x10, .shift = 4, .invert = false };
    out->dimmer_id         = 0x2FA;
    out->dimmer_byte_idx   = 2;
    out->dimmer_max_raw    = 200;
}

void sb_can_jk_init(sb_can_jk_ctx_t *ctx, const sb_can_jk_profile_t *profile_opt) {
    sb_can_jk_profile_t prof_copy;
    if (profile_opt != NULL) {
        prof_copy = *profile_opt;
    } else {
        sb_can_jk_default_profile(&prof_copy);
    }
    memset(ctx, 0, sizeof(*ctx));
    ctx->profile = prof_copy;
    ctx->state.dimmer_pct = 100;
}

void sb_can_jk_set_sniffer(sb_can_jk_ctx_t *ctx, sb_can_sniffer_cb_t cb, void *user_ctx) {
    ctx->sniffer_cb  = cb;
    ctx->sniffer_ctx = user_ctx;
}

static bool eval_bit_sig(const sb_can_frame_t *f, const sb_can_bit_sig_t *s, bool *out_val) {
    uint8_t dlc = (f->dlc > SB_CAN_DATA_LEN) ? SB_CAN_DATA_LEN : f->dlc;
    if (s->id == 0 || f->id != s->id || s->byte_idx >= dlc || s->shift > 7) {
        return false;
    }
    bool v = ((f->data[s->byte_idx] & s->mask) >> s->shift) != 0;
    *out_val = s->invert ? !v : v;
    return true;
}

void sb_can_jk_process_frame(sb_can_jk_ctx_t *ctx, const sb_can_frame_t *f, uint32_t now_ms) {
    if (f == NULL || f->rtr) {
        return;
    }
    ctx->state.bus_active = true;
    ctx->state.last_rx_ms = now_ms;
    ctx->state.rx_count++;

    ctx->log[ctx->log_head].ts_ms = now_ms;
    ctx->log[ctx->log_head].frame = *f;
    ctx->log_head = (ctx->log_head + 1U) % SB_CAN_LOG_CAP;
    if (ctx->log_count < SB_CAN_LOG_CAP) {
        ctx->log_count++;
    }

    if (ctx->sniffer_cb != NULL) {
        ctx->sniffer_cb(ctx->sniffer_ctx, f, now_ms);
    }

    bool b = false;
    if (eval_bit_sig(f, &ctx->profile.sig_ign_run, &b)) {
        ctx->state.ign_run = b;
        ctx->ign_rx_ms = now_ms;
        ctx->ign_seen = true;
    }
    if (eval_bit_sig(f, &ctx->profile.sig_ign_acc, &b)) {
        ctx->state.ign_acc = b;
        ctx->ign_rx_ms = now_ms;
        ctx->ign_seen = true;
    }
    if (eval_bit_sig(f, &ctx->profile.sig_high_beam, &b)) {
        ctx->state.high_beam = b;
        ctx->lights_rx_ms = now_ms;
        ctx->lights_seen = true;
    }
    if (eval_bit_sig(f, &ctx->profile.sig_reverse, &b)) {
        ctx->state.reverse = b;
        ctx->gear_rx_ms = now_ms;
        ctx->gear_seen = true;
    }
    if (eval_bit_sig(f, &ctx->profile.sig_park_brake, &b)) {
        ctx->state.park_brake = b;
        ctx->doors_rx_ms = now_ms;
        ctx->doors_seen = true;
    }
    if (eval_bit_sig(f, &ctx->profile.sig_door_driver, &b)) {
        ctx->state.door_driver = b;
        ctx->doors_rx_ms = now_ms;
        ctx->doors_seen = true;
    }
    if (eval_bit_sig(f, &ctx->profile.sig_door_pass, &b)) {
        ctx->state.door_passenger = b;
        ctx->doors_rx_ms = now_ms;
        ctx->doors_seen = true;
    }
    if (eval_bit_sig(f, &ctx->profile.sig_door_rl, &b)) {
        ctx->state.door_rear_left = b;
        ctx->doors_rx_ms = now_ms;
        ctx->doors_seen = true;
    }
    if (eval_bit_sig(f, &ctx->profile.sig_door_rr, &b)) {
        ctx->state.door_rear_right = b;
        ctx->doors_rx_ms = now_ms;
        ctx->doors_seen = true;
    }
    if (eval_bit_sig(f, &ctx->profile.sig_door_tailgate, &b)) {
        ctx->state.door_tailgate = b;
        ctx->doors_rx_ms = now_ms;
        ctx->doors_seen = true;
    }

    ctx->state.any_door_open = ctx->state.door_driver || ctx->state.door_passenger ||
                               ctx->state.door_rear_left || ctx->state.door_rear_right ||
                               ctx->state.door_tailgate;

    uint8_t dlc = (f->dlc > SB_CAN_DATA_LEN) ? SB_CAN_DATA_LEN : f->dlc;
    if (ctx->profile.dimmer_id != 0 && f->id == ctx->profile.dimmer_id &&
        ctx->profile.dimmer_byte_idx < dlc && ctx->profile.dimmer_max_raw > 0) {
        uint8_t raw = f->data[ctx->profile.dimmer_byte_idx];
        uint32_t pct = ((uint32_t)raw * 100U) / ctx->profile.dimmer_max_raw;
        ctx->state.dimmer_pct = (uint8_t)(pct > 100U ? 100U : pct);
    }
}

static void clear_door_signals(sb_can_jk_ctx_t *ctx) {
    ctx->state.door_driver     = false;
    ctx->state.door_passenger  = false;
    ctx->state.door_rear_left  = false;
    ctx->state.door_rear_right = false;
    ctx->state.door_tailgate   = false;
    ctx->state.any_door_open   = false;
    ctx->state.park_brake      = false;
}

void sb_can_jk_poll(sb_can_jk_ctx_t *ctx, const sb_hal_t *hal, uint32_t now_ms) {
    sb_can_frame_t frame;
    for (int i = 0; i < 32 && hal->can_rx(hal->ctx, &frame); i++) {
        sb_can_jk_process_frame(ctx, &frame, now_ms);
    }

    uint32_t tmo = ctx->profile.bus_timeout_ms;
    if (ctx->state.bus_active && (uint32_t)(now_ms - ctx->state.last_rx_ms) >= tmo) {
        ctx->state.bus_active = false;
        ctx->state.reverse    = false;
        ctx->state.high_beam  = false;
        ctx->state.ign_run    = false;
        ctx->state.ign_acc    = false;
        ctx->ign_seen         = false;
        ctx->lights_seen      = false;
        ctx->gear_seen        = false;
        ctx->doors_seen       = false;
        clear_door_signals(ctx);
        return;
    }

    if (ctx->ign_seen && (uint32_t)(now_ms - ctx->ign_rx_ms) >= tmo) {
        ctx->state.ign_run = false;
        ctx->state.ign_acc = false;
        ctx->ign_seen      = false;
    }
    if (ctx->lights_seen && (uint32_t)(now_ms - ctx->lights_rx_ms) >= tmo) {
        ctx->state.high_beam = false;
        ctx->lights_seen     = false;
    }
    if (ctx->gear_seen && (uint32_t)(now_ms - ctx->gear_rx_ms) >= tmo) {
        ctx->state.reverse = false;
        ctx->gear_seen     = false;
    }
    if (ctx->doors_seen && (uint32_t)(now_ms - ctx->doors_rx_ms) >= tmo) {
        clear_door_signals(ctx);
        ctx->doors_seen = false;
    }
}
