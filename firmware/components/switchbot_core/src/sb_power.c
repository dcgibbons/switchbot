#include "sb_power.h"
#include <string.h>

#define SB_IGN_DEBOUNCE_MS 30U

void sb_power_default_cfg(sb_power_cfg_t *cfg) {
    cfg->camp_mode_enabled   = true;
    cfg->camp_timeout_ms     = 60U * 60U * 1000U; /* 60 minutes */
    cfg->idle_sleep_delay_ms = 2000U;
    cfg->lvc_cutoff_mv       = 11800U;
    cfg->lvc_recover_mv      = 12600U;
    cfg->lvc_debounce_ms     = 5000U;
    cfg->crank_blank_ms      = 10000U;
    /* ESP32-S3 die temp runs ~15-20 C above closed-case cabin ambient */
    cfg->temp_warn_c10       = 900;  /* 90.0 C die */
    cfg->temp_shed_c10       = 950;  /* 95.0 C die */
    cfg->temp_shutdown_c10   = 1000; /* 100.0 C die */
    cfg->temp_hyst_c10       = 50;   /* 5.0 C */
}

static uint16_t convert_vbatt_mv(int adc_mv) {
    if (adc_mv <= 20) {
        return 0;
    }
    int mv = (adc_mv * (SB_VBATT_R_TOP_KOHM + SB_VBATT_R_BOT_KOHM)) / SB_VBATT_R_BOT_KOHM;
    return (uint16_t)(mv + SB_VBATT_DIODE_DROP_MV);
}

static void update_thermal(sb_power_ctx_t *ctx, int16_t temp_c10) {
    ctx->die_temp_c10 = temp_c10;
    const sb_power_cfg_t *c = &ctx->cfg;

    switch (ctx->thermal) {
    case SB_THERMAL_OK:
        if (temp_c10 >= c->temp_shutdown_c10)      ctx->thermal = SB_THERMAL_SHUTDOWN;
        else if (temp_c10 >= c->temp_shed_c10)     ctx->thermal = SB_THERMAL_SHED;
        else if (temp_c10 >= c->temp_warn_c10)     ctx->thermal = SB_THERMAL_WARN;
        break;
    case SB_THERMAL_WARN:
        if (temp_c10 >= c->temp_shutdown_c10)                      ctx->thermal = SB_THERMAL_SHUTDOWN;
        else if (temp_c10 >= c->temp_shed_c10)                     ctx->thermal = SB_THERMAL_SHED;
        else if (temp_c10 <= c->temp_warn_c10 - c->temp_hyst_c10) ctx->thermal = SB_THERMAL_OK;
        break;
    case SB_THERMAL_SHED:
        if (temp_c10 >= c->temp_shutdown_c10)                      ctx->thermal = SB_THERMAL_SHUTDOWN;
        else if (temp_c10 <= c->temp_shed_c10 - c->temp_hyst_c10) ctx->thermal = SB_THERMAL_WARN;
        break;
    case SB_THERMAL_SHUTDOWN:
        if (temp_c10 <= c->temp_shutdown_c10 - c->temp_hyst_c10) ctx->thermal = SB_THERMAL_SHED;
        break;
    }
}

static void update_lvc(sb_power_ctx_t *ctx, uint32_t now_ms) {
    if (ctx->vbatt_mv >= 12000U) {
        ctx->crank_dip_blanked = false;
    } else if (ctx->ign_on && ctx->vbatt_mv > 0 && ctx->vbatt_mv < 9500U &&
               !ctx->crank_blank_active && !ctx->crank_dip_blanked) {
        /* Re-arm one 10s cold-crank blank if driver starts cranking after idling key-ON */
        ctx->crank_blank_active = true;
        ctx->crank_dip_blanked  = true;
        ctx->crank_started_ms   = now_ms;
    }

    if (ctx->crank_blank_active) {
        if ((uint32_t)(now_ms - ctx->crank_started_ms) >= ctx->cfg.crank_blank_ms) {
            ctx->crank_blank_active = false;
        } else {
            ctx->below_lvc_timing = false;
            return;
        }
    }

    /* USB-only bench powering (vbatt == 0) does not trip battery LVC */
    if (ctx->vbatt_mv == 0) {
        ctx->below_lvc_timing = false;
        ctx->lvc_tripped = false;
        return;
    }

    if (!ctx->lvc_tripped) {
        if (ctx->vbatt_mv < ctx->cfg.lvc_cutoff_mv) {
            if (!ctx->below_lvc_timing) {
                ctx->below_lvc_timing = true;
                ctx->below_lvc_since_ms = now_ms;
            } else if ((uint32_t)(now_ms - ctx->below_lvc_since_ms) >= ctx->cfg.lvc_debounce_ms) {
                ctx->lvc_tripped = true;
            }
        } else {
            ctx->below_lvc_timing = false;
        }
    } else {
        if (ctx->vbatt_mv >= ctx->cfg.lvc_recover_mv) {
            ctx->lvc_tripped = false;
            ctx->below_lvc_timing = false;
        }
    }
}

static void update_ign(sb_power_ctx_t *ctx, const sb_hal_t *hal, uint32_t now_ms) {
    int ign_mv = hal->adc_read_mv(hal->ctx, SB_GPIO_IGN_SENSE);
    bool raw_ign = ctx->ign_on;
    if (!ctx->ign_on && ign_mv >= SB_IGN_ON_MV) {
        raw_ign = true;
    } else if (ctx->ign_on && ign_mv <= SB_IGN_OFF_MV) {
        raw_ign = false;
    }

    if (ctx->state == SB_PWR_BOOT) {
        ctx->ign_on = raw_ign;
        ctx->ign_candidate = raw_ign;
        ctx->ign_candidate_since_ms = now_ms;
        if (raw_ign) {
            ctx->crank_blank_active = true;
            ctx->crank_started_ms = now_ms;
        }
        return;
    }

    if (raw_ign != ctx->ign_candidate) {
        ctx->ign_candidate = raw_ign;
        ctx->ign_candidate_since_ms = now_ms;
    }
    if (ctx->ign_candidate != ctx->ign_on &&
        (uint32_t)(now_ms - ctx->ign_candidate_since_ms) >= SB_IGN_DEBOUNCE_MS) {
        ctx->ign_on = ctx->ign_candidate;
        if (ctx->ign_on) {
            ctx->crank_blank_active = true;
            ctx->crank_dip_blanked  = false;
            ctx->crank_started_ms   = now_ms;
        } else {
            ctx->crank_blank_active = false;
        }
    }
}

void sb_power_init(sb_power_ctx_t *ctx, const sb_hal_t *hal, const sb_power_cfg_t *cfg_opt) {
    sb_power_cfg_t cfg_copy;
    if (cfg_opt != NULL) {
        cfg_copy = *cfg_opt;
    } else {
        sb_power_default_cfg(&cfg_copy);
    }
    memset(ctx, 0, sizeof(*ctx));
    ctx->cfg = cfg_copy;

    uint32_t now = hal->now_ms(hal->ctx);
    ctx->state = SB_PWR_BOOT;
    ctx->state_entered_ms = now;

    /* Enable V_3V3_BIAS (Q11 + Q12) & pulse TJA1055T/3 EN+STB HIGH to clear PWON latch */
    hal->gpio_write(hal->ctx, SB_GPIO_BIAS_EN_N, 0);
    ctx->bias_enabled = true;
    hal->gpio_write(hal->ctx, SB_GPIO_CAN_EN, 1);
    ctx->can_enabled = true;
    ctx->tja1055_pwon_cleared = true;
}

void sb_power_set_cfg(sb_power_ctx_t *ctx, const sb_power_cfg_t *cfg) {
    if (cfg != NULL) {
        ctx->cfg = *cfg;
    }
}

void sb_power_step(sb_power_ctx_t *ctx, const sb_hal_t *hal, bool can_bus_active, uint32_t now_ms) {
    ctx->vbatt_mv = convert_vbatt_mv(hal->adc_read_mv(hal->ctx, SB_GPIO_VBATT_ADC));
    update_ign(ctx, hal, now_ms);
    update_lvc(ctx, now_ms);
    update_thermal(ctx, hal->read_die_temp_c10(hal->ctx));

    /* Keep bench USB-C power (vbatt == 0) and active OTA transfers awake */
    bool usb_bench = (ctx->vbatt_mv == 0);
    bool active_wake_present = ctx->ign_on || can_bus_active || ctx->sleep_inhibited || usb_bench;

    switch (ctx->state) {
    case SB_PWR_BOOT:
        ctx->state = SB_PWR_ACTIVE;
        ctx->state_entered_ms = now_ms;
        break;

    case SB_PWR_ACTIVE:
        if (!ctx->bias_enabled) {
            hal->gpio_write(hal->ctx, SB_GPIO_BIAS_EN_N, 0);
            ctx->bias_enabled = true;
        }
        if (!ctx->can_enabled) {
            hal->gpio_write(hal->ctx, SB_GPIO_CAN_EN, 1);
            ctx->can_enabled = true;
            ctx->tja1055_pwon_cleared = true;
        }
        if (!active_wake_present) {
            if (ctx->cfg.camp_mode_enabled && ctx->cfg.camp_timeout_ms > 0 && !ctx->lvc_tripped) {
                ctx->state = SB_PWR_CAMP_MODE;
                ctx->state_entered_ms = now_ms;
                ctx->camp_deadline_ms = now_ms + ctx->cfg.camp_timeout_ms;
                ctx->camp_remaining_ms = ctx->cfg.camp_timeout_ms;
            } else if ((uint32_t)(now_ms - ctx->state_entered_ms) >= ctx->cfg.idle_sleep_delay_ms) {
                ctx->state = SB_PWR_SLEEP_PREP;
                ctx->state_entered_ms = now_ms;
            }
        } else {
            ctx->state_entered_ms = now_ms;
        }
        break;

    case SB_PWR_CAMP_MODE:
        if (active_wake_present) {
            ctx->state = SB_PWR_ACTIVE;
            ctx->state_entered_ms = now_ms;
            ctx->camp_remaining_ms = 0;
        } else if (ctx->lvc_tripped || !ctx->cfg.camp_mode_enabled || ctx->cfg.camp_timeout_ms == 0U) {
            ctx->camp_remaining_ms = 0;
            ctx->state = SB_PWR_SLEEP_PREP;
            ctx->state_entered_ms = now_ms;
        } else {
            int32_t rem = (int32_t)(ctx->camp_deadline_ms - now_ms);
            if (rem <= 0) {
                ctx->camp_remaining_ms = 0;
                ctx->state = SB_PWR_SLEEP_PREP;
                ctx->state_entered_ms = now_ms;
            } else {
                ctx->camp_remaining_ms = (uint32_t)rem;
            }
        }
        break;

    case SB_PWR_SLEEP_PREP:
    case SB_PWR_DEEP_SLEEP:
        break;
    }
}

void sb_power_prepare_and_sleep(sb_power_ctx_t *ctx, const sb_hal_t *hal) {
    /* Hardware requirement: TJA1055T/3 PWON latch on RXD must be cleared via CAN_EN HIGH pulse before sleep */
    if (!ctx->tja1055_pwon_cleared) {
        if (!ctx->bias_enabled) {
            hal->gpio_write(hal->ctx, SB_GPIO_BIAS_EN_N, 0);
            ctx->bias_enabled = true;
        }
        hal->gpio_write(hal->ctx, SB_GPIO_CAN_EN, 1);
        ctx->tja1055_pwon_cleared = true;
    }

    /* Put TJA1055T/3 into Standby/Sleep-wake mode and disable V_3V3_BIAS rail */
    hal->gpio_write(hal->ctx, SB_GPIO_CAN_EN, 0);
    ctx->can_enabled = false;
    hal->gpio_write(hal->ctx, SB_GPIO_BIAS_EN_N, 1);
    ctx->bias_enabled = false;

    ctx->state = SB_PWR_DEEP_SLEEP;
    /* Rev C requirement: Wake strictly on IGN_SENSE (GPIO5 HIGH) & CAN_RX (RTC_GPIO3 LOW) */
    hal->enter_deep_sleep(hal->ctx, true, true);
}
