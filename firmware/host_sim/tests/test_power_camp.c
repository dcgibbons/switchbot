#include "mock_hal.h"
#include "sb_app.h"
#include "sb_pins.h"
#include <assert.h>
#include <stdio.h>

static void step_ms(mock_hal_state_t *m, sb_app_t *app, uint32_t total_ms, uint32_t step) {
    for (uint32_t t = 0; t < total_ms; t += step) {
        mock_hal_advance_ms(m, step);
        sb_app_tick(app);
    }
}

int main(void) {
    mock_hal_state_t m;
    sb_hal_t hal;
    mock_hal_init(&m, &hal);

    sb_app_t app;
    sb_app_init(&app, &hal, true);

    /* 1. Boot clears TJA1055T/3 PWON latch and enables V_3V3_BIAS */
    sb_app_tick(&app);
    assert(app.power.state == SB_PWR_ACTIVE);
    assert(app.power.tja1055_pwon_cleared);
    assert(m.pwon_cleared_observed);
    assert(m.gpio_out[SB_GPIO_BIAS_EN_N] == 0);
    assert(m.gpio_out[SB_GPIO_CAN_EN] == 1);

    /* 2. Cold Crank 6.0V ride-through: IGN stays ON, LVC must NOT falsely trip within crank window */
    m.vbatt_mv = 6000;
    m.ign_term_mv = 6000; /* ~2357 mV ADC > 1800 mV ON threshold */
    step_ms(&m, &app, 6000, 100);
    assert(app.power.ign_on);
    assert(!app.power.lvc_tripped);
    assert(app.power.state == SB_PWR_ACTIVE);

    /* Alternator recovers to 14.2V */
    m.vbatt_mv = 14200;
    m.ign_term_mv = 14200;
    step_ms(&m, &app, 1000, 100);
    assert(app.power.vbatt_mv >= 14100 && app.power.vbatt_mv <= 14300);

    /* Turn on IN1 (non-camp, GND active -> OUT1) and IN5 (camp-allowed -> OUT5) */
    mock_hal_set_input_level(&m, 0, SB_IN_GND);
    mock_hal_set_input_level(&m, 4, SB_IN_GND);
    step_ms(&m, &app, 50, 10);
    assert(m.gpio_out[SB_GPIO_OUT[0]] == 1);
    assert(m.gpio_out[SB_GPIO_OUT[4]] == 1);
    mock_hal_set_input_level(&m, 0, SB_IN_OPEN);
    mock_hal_set_input_level(&m, 4, SB_IN_OPEN);
    step_ms(&m, &app, 50, 10);

    /* Brief 10ms IGN glitch must NOT drop IGN */
    m.ign_term_mv = 0;
    step_ms(&m, &app, 10, 10);
    assert(app.power.ign_on);
    m.ign_term_mv = 14200;
    step_ms(&m, &app, 20, 10);

    /* 3. Turn IGN OFF (>30ms debounce) -> enters Camp Mode: non-camp OUT1 drops, OUT5 stays ON */
    m.ign_term_mv = 0;
    m.vbatt_mv = 12400;
    step_ms(&m, &app, 40, 10);
    assert(!app.power.ign_on);
    assert(app.power.state == SB_PWR_CAMP_MODE);
    assert(m.gpio_out[SB_GPIO_OUT[0]] == 0);
    assert(m.gpio_out[SB_GPIO_OUT[4]] == 1);

    /* 4. Universal inputs (IN1..IN8) must NOT configure or trigger wake from sleep; check after timeout */
    /* Shorten camp timeout for deterministic simulation test to 5 seconds */
    sb_power_cfg_t pcfg = app.power.cfg;
    pcfg.camp_timeout_ms = 5000;
    sb_power_set_cfg(&app.power, &pcfg);
    app.power.camp_deadline_ms = m.time_ms + 5000;

    step_ms(&m, &app, 4900, 100);
    assert(app.power.state == SB_PWR_CAMP_MODE);
    assert(!m.sleep_entered);

    step_ms(&m, &app, 200, 100);
    assert(m.sleep_entered);
    assert(app.power.state == SB_PWR_DEEP_SLEEP);
    assert(m.sleep_wake_ign_high);
    assert(m.sleep_wake_can_rx_low);
    assert(m.bias_en_n_at_sleep == 1); /* BIAS_EN_N HIGH -> V_3V3_BIAS off */
    assert(m.can_en_at_sleep == 0);    /* TJA1055T/3 standby */
    assert(m.all_outputs_zero_at_sleep);

    /* 5. Re-wake on IGN HIGH, verify LVC trips in Camp Mode if battery dips below 11.8V for 5s */
    mock_hal_wake_reset(&m);
    m.ign_term_mv = 12500;
    m.vbatt_mv = 12500;
    sb_power_init(&app.power, &hal, &pcfg);
    sb_app_tick(&app);
    assert(app.power.state == SB_PWR_ACTIVE);

    /* Now turn IGN OFF -> enters Camp Mode */
    m.ign_term_mv = 0;
    pcfg.camp_timeout_ms = 600000; /* 10 min */
    sb_power_set_cfg(&app.power, &pcfg);
    step_ms(&m, &app, 40, 10);
    assert(app.power.state == SB_PWR_CAMP_MODE);

    /* Battery drops to 11.5V -> after 4s still waiting, after 5.1s LVC trips -> sleeps immediately */
    m.vbatt_mv = 11500;
    step_ms(&m, &app, 4000, 200);
    assert(!app.power.lvc_tripped);
    assert(!m.sleep_entered);

    step_ms(&m, &app, 1200, 200);
    assert(app.power.lvc_tripped);
    assert(m.sleep_entered);
    assert(m.all_outputs_zero_at_sleep);

    /* 6. +85C ambient / die thermal protection: Warn @ 90C, Shed priority < 2 @ 95C, Shutdown @ 100C */
    mock_hal_wake_reset(&m);
    m.vbatt_mv = 13800;
    m.ign_term_mv = 13800;
    sb_app_init(&app, &hal, true);
    /* Turn on IN1 (priority 1) and IN5 (priority 3) */
    mock_hal_set_input_level(&m, 0, SB_IN_GND);
    mock_hal_set_input_level(&m, 4, SB_IN_GND);
    step_ms(&m, &app, 50, 10);
    assert(m.gpio_out[SB_GPIO_OUT[0]] == 1);
    assert(m.gpio_out[SB_GPIO_OUT[4]] == 1);

    m.die_temp_c10 = 910; /* 91.0 C die -> WARN, all outputs still on */
    sb_app_tick(&app);
    assert(app.power.thermal == SB_THERMAL_WARN);
    assert(m.gpio_out[SB_GPIO_OUT[0]] == 1 && m.gpio_out[SB_GPIO_OUT[4]] == 1);

    m.die_temp_c10 = 960; /* 96.0 C die -> SHED low priority OUT1, keep high priority OUT5 */
    sb_app_tick(&app);
    assert(app.power.thermal == SB_THERMAL_SHED);
    assert(m.gpio_out[SB_GPIO_OUT[0]] == 0);
    assert(m.gpio_out[SB_GPIO_OUT[4]] == 1);

    m.die_temp_c10 = 1010; /* 101.0 C die -> SHUTDOWN all */
    sb_app_tick(&app);
    assert(app.power.thermal == SB_THERMAL_SHUTDOWN);
    assert(m.gpio_out[SB_GPIO_OUT[4]] == 0);

    /* 7. USB-C bench power (vbatt == 0) must stay awake even with Camp disabled and IGN OFF */
    mock_hal_wake_reset(&m);
    m.die_temp_c10 = 250;
    m.vbatt_mv = 0;
    m.ign_term_mv = 0;
    pcfg.camp_mode_enabled = false;
    sb_app_init(&app, &hal, true);
    sb_power_set_cfg(&app.power, &pcfg);
    step_ms(&m, &app, 3000, 100);
    assert(!m.sleep_entered && app.power.state == SB_PWR_ACTIVE);

    /* 8. Disabling Camp Mode while already in SB_PWR_CAMP_MODE transitions to sleep immediately */
    mock_hal_wake_reset(&m);
    m.vbatt_mv = 12500;
    m.ign_term_mv = 12500;
    sb_app_init(&app, &hal, true);
    pcfg = app.power.cfg;
    pcfg.camp_mode_enabled = true;
    pcfg.camp_timeout_ms = 600000;
    sb_power_set_cfg(&app.power, &pcfg);
    sb_app_tick(&app);
    assert(app.power.state == SB_PWR_ACTIVE);

    m.ign_term_mv = 0;
    step_ms(&m, &app, 40, 10);
    assert(app.power.state == SB_PWR_CAMP_MODE);

    pcfg.camp_mode_enabled = false;
    sb_power_set_cfg(&app.power, &pcfg);
    mock_hal_advance_ms(&m, 10);
    sb_app_tick(&app);
    assert(m.sleep_entered);
    assert(app.power.state == SB_PWR_DEEP_SLEEP);

    printf("test_power_camp: PASS\n");
    return 0;
}
