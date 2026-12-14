#include "sb_app.h"
#include "sb_storage.h"
#include <stdio.h>
#include <string.h>

void sb_app_init(sb_app_t *app, const sb_hal_t *hal, bool load_jk_defaults) {
    memset(app, 0, sizeof(*app));
    app->hal = hal;

    sb_inputs_init(&app->inputs);
    sb_can_jk_init(&app->can, NULL);
    sb_power_init(&app->power, hal, NULL);
    sb_outputs_init(&app->outputs);
    sb_rules_init(&app->rules);
    sb_rgb_init(&app->rgb);

    snprintf(app->wifi_cfg.ap_ssid, sizeof(app->wifi_cfg.ap_ssid), "SwitchBot-RevC");
    snprintf(app->wifi_cfg.ap_pass, sizeof(app->wifi_cfg.ap_pass), "switchbot123");
    app->wifi_cfg.idle_timeout_min = 10;
    app->wifi_cfg.ap_on_boot       = true;
    app->wifi_cfg.ble_passkey      = 123456U;

    if (load_jk_defaults) {
        sb_rules_load_jk_defaults(&app->rules, &app->inputs, &app->outputs);
    }

    (void)sb_storage_load(app);

    /* Active-LOW status LEDs off initially until first tick */
    hal->gpio_write(hal->ctx, SB_GPIO_LED_CAN_N, 1);
    hal->gpio_write(hal->ctx, SB_GPIO_LED_HB_N, 1);
}

void sb_app_tick(sb_app_t *app) {
    uint32_t now_ms = app->hal->now_ms(app->hal->ctx);

    sb_inputs_scan(&app->inputs, app->hal, now_ms);
    sb_can_jk_poll(&app->can, app->hal, now_ms);
    sb_power_step(&app->power, app->hal, app->can.state.bus_active, now_ms);

    if (app->power.state == SB_PWR_SLEEP_PREP) {
        sb_outputs_all_off(&app->outputs, app->hal);
        sb_rgb_all_off(&app->rgb, app->hal);
        app->hal->gpio_write(app->hal->ctx, SB_GPIO_LED_CAN_N, 1);
        app->hal->gpio_write(app->hal->ctx, SB_GPIO_LED_HB_N, 1);
        sb_power_prepare_and_sleep(&app->power, app->hal);
        return;
    }

    sb_rules_evaluate(&app->rules, &app->inputs, &app->can.state,
                      app->power.ign_on, &app->outputs);
    sb_outputs_apply(&app->outputs, app->hal, app->power.state, app->power.thermal);
    sb_rgb_step(&app->rgb, app->hal, app->power.state, app->power.thermal,
                &app->can.state, now_ms);

    /* Side-view status LEDs (active-LOW sinks on V_3V3_BIAS) */
    app->hal->gpio_write(app->hal->ctx, SB_GPIO_LED_CAN_N, app->can.state.bus_active ? 0 : 1);

    uint32_t hb_period = (app->power.state == SB_PWR_CAMP_MODE) ? 1000U : 250U;
    if ((uint32_t)(now_ms - app->last_hb_toggle_ms) >= hb_period) {
        app->last_hb_toggle_ms = now_ms;
        app->hb_led_on = !app->hb_led_on;
    }
    app->hal->gpio_write(app->hal->ctx, SB_GPIO_LED_HB_N, app->hb_led_on ? 0 : 1);
}

void sb_app_set_manual_output(sb_app_t *app, uint8_t ch, bool override_on, bool on) {
    sb_outputs_set_manual(&app->outputs, ch, override_on, on);
}

void sb_app_get_telemetry(const sb_app_t *app, sb_telemetry_t *out) {
    memset(out, 0, sizeof(*out));
    out->power_state          = app->power.state;
    out->thermal_state        = app->power.thermal;
    out->vbatt_mv             = app->power.vbatt_mv;
    out->ign_on               = app->power.ign_on;
    out->lvc_tripped          = app->power.lvc_tripped;
    out->bias_enabled         = app->power.bias_enabled;
    out->can_enabled          = app->power.can_enabled;
    out->tja1055_pwon_cleared = app->power.tja1055_pwon_cleared;
    out->die_temp_c10         = app->power.die_temp_c10;
    out->camp_remaining_ms    = app->power.camp_remaining_ms;
    out->can                  = app->can.state;

    for (uint8_t i = 0; i < SB_NUM_INPUTS; i++) {
        out->in_level[i]  = app->inputs.ch[i].debounced_level;
        out->in_active[i] = app->inputs.ch[i].active;
        out->in_toggle[i] = app->inputs.ch[i].toggle_state;
    }
    for (uint8_t i = 0; i < SB_NUM_OUTPUTS; i++) {
        out->out_on[i] = app->outputs.applied_on[i];
    }
}
