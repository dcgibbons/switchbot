#include "sb_rgb.h"
#include <string.h>

void sb_rgb_init(sb_rgb_ctx_t *ctx) {
    memset(ctx, 0, sizeof(*ctx));
    ctx->cfg[0] = (sb_rgb_zone_cfg_t){
        .mode = SB_RGB_COURTESY_FADE,
        .color = { 255, 180, 90 },
        .led_count = 16,
        .brightness = 255,
        .camp_allowed = true,
    };
    ctx->cfg[1] = (sb_rgb_zone_cfg_t){
        .mode = SB_RGB_ROCK_LIGHT,
        .color = { 255, 195, 110 },
        .led_count = 16,
        .brightness = 200,
        .camp_allowed = true,
    };
}

void sb_rgb_set_zone_cfg(sb_rgb_ctx_t *ctx, int zone, const sb_rgb_zone_cfg_t *cfg) {
    if (zone >= 0 && zone < SB_NUM_RGB_ZONES && cfg != NULL) {
        ctx->cfg[zone] = *cfg;
        if (ctx->cfg[zone].led_count > SB_MAX_RGB_LEDS) {
            ctx->cfg[zone].led_count = SB_MAX_RGB_LEDS;
        }
    }
}

static sb_rgb_color_t scale_color(sb_rgb_color_t c, uint8_t scale) {
    sb_rgb_color_t out;
    out.r = (uint8_t)(((uint16_t)c.r * scale) / 255U);
    out.g = (uint8_t)(((uint16_t)c.g * scale) / 255U);
    out.b = (uint8_t)(((uint16_t)c.b * scale) / 255U);
    return out;
}

void sb_rgb_step(sb_rgb_ctx_t *ctx, const sb_hal_t *hal,
                 sb_power_state_t pwr_state, sb_thermal_state_t thermal_state,
                 const sb_can_state_t *can, uint32_t now_ms) {
    uint32_t dt = now_ms - ctx->last_update_ms;
    if (ctx->last_update_ms == 0 && now_ms > 0) {
        dt = 10;
    }
    ctx->last_update_ms = now_ms;
    uint8_t fade_step = (uint8_t)((dt / 4U) > 255U ? 255U : (dt / 4U));
    if (fade_step == 0 && dt > 0) {
        fade_step = 1;
    }

    for (int z = 0; z < SB_NUM_RGB_ZONES; z++) {
        const sb_rgb_zone_cfg_t *cfg = &ctx->cfg[z];
        uint8_t count = cfg->led_count;
        if (count == 0) {
            continue;
        }

        bool allowed = (thermal_state != SB_THERMAL_SHUTDOWN) &&
                       ((pwr_state == SB_PWR_ACTIVE) ||
                        (pwr_state == SB_PWR_CAMP_MODE && cfg->camp_allowed));

        sb_rgb_color_t px = { 0, 0, 0 };
        if (allowed) {
            switch (cfg->mode) {
            case SB_RGB_OFF:
                break;
            case SB_RGB_SOLID:
                px = scale_color(cfg->color, cfg->brightness);
                break;
            case SB_RGB_COURTESY_FADE: {
                uint8_t target = can->any_door_open ? cfg->brightness : 0;
                if (ctx->fade_level[z] < target) {
                    uint16_t next = (uint16_t)ctx->fade_level[z] + fade_step;
                    ctx->fade_level[z] = (next > target) ? target : (uint8_t)next;
                } else if (ctx->fade_level[z] > target) {
                    int next = (int)ctx->fade_level[z] - (int)fade_step;
                    ctx->fade_level[z] = (next < (int)target) ? target : (uint8_t)next;
                }
                px = scale_color(cfg->color, ctx->fade_level[z]);
                break;
            }
            case SB_RGB_DIMMER_LINKED: {
                uint8_t scale = (uint8_t)(((uint16_t)cfg->brightness * can->dimmer_pct) / 100U);
                px = scale_color(cfg->color, scale);
                break;
            }
            case SB_RGB_ROCK_LIGHT: {
                sb_rgb_color_t warm = { 255, 195, 110 };
                px = scale_color(warm, cfg->brightness);
                break;
            }
            }
        } else {
            ctx->fade_level[z] = 0;
        }

        for (uint8_t i = 0; i < count; i++) {
            ctx->pixels[z][i] = px;
        }
        bool changed = !ctx->tx_valid[z] ||
                       ctx->last_tx_count[z] != count ||
                       ctx->last_tx_px[z].r != px.r ||
                       ctx->last_tx_px[z].g != px.g ||
                       ctx->last_tx_px[z].b != px.b;
        bool periodic = (uint32_t)(now_ms - ctx->last_tx_ms[z]) >= 500U;
        if (changed || periodic) {
            ctx->tx_valid[z]      = true;
            ctx->last_tx_px[z]    = px;
            ctx->last_tx_count[z] = count;
            ctx->last_tx_ms[z]    = now_ms;
            hal->rgb_write(hal->ctx, z, ctx->pixels[z], count);
        }
    }
}

void sb_rgb_all_off(sb_rgb_ctx_t *ctx, const sb_hal_t *hal) {
    for (int z = 0; z < SB_NUM_RGB_ZONES; z++) {
        ctx->fade_level[z] = 0;
        memset(ctx->pixels[z], 0, sizeof(ctx->pixels[z]));
        uint8_t count = ctx->cfg[z].led_count ? ctx->cfg[z].led_count : 1;
        ctx->tx_valid[z]      = true;
        ctx->last_tx_px[z]    = (sb_rgb_color_t){ 0, 0, 0 };
        ctx->last_tx_count[z] = count;
        hal->rgb_write(hal->ctx, z, ctx->pixels[z], count);
    }
}
