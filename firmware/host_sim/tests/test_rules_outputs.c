#include "mock_hal.h"
#include "sb_app.h"
#include "sb_pins.h"
#include <assert.h>
#include <stdio.h>

static void step_ms(mock_hal_state_t *m, sb_app_t *app, uint32_t total_ms) {
    for (uint32_t t = 0; t < total_ms; t += 10) {
        mock_hal_advance_ms(m, 10);
        sb_app_tick(app);
    }
}

int main(void) {
    mock_hal_state_t m;
    sb_hal_t hal;
    mock_hal_init(&m, &hal);

    sb_app_t app;
    sb_app_init(&app, &hal, true);
    sb_app_tick(&app);

    /* 1. CAN-IHS Reverse activates OUT7 (backup lights), clearing when CAN frame clears */
    mock_hal_push_can_rx(&m, &(sb_can_frame_t){ .id = 0x214, .dlc = 2, .data = { 0x10, 0x00 } });
    step_ms(&m, &app, 20);
    assert(m.gpio_out[SB_GPIO_OUT[6]] == 1);
    assert(app.outputs.applied_on[6]);
    assert(m.gpio_out[SB_GPIO_LED_CAN_N] == 0); /* CAN activity LED ON (active LOW) */

    mock_hal_push_can_rx(&m, &(sb_can_frame_t){ .id = 0x214, .dlc = 2, .data = { 0x00, 0x00 } });
    step_ms(&m, &app, 20);
    assert(m.gpio_out[SB_GPIO_OUT[6]] == 0);
    assert(!app.outputs.applied_on[6]);

    /* 2. High-Beam + IN7 interlock: High-Beam alone must NOT light OUT8; only both ON activates OUT8 */
    mock_hal_push_can_rx(&m, &(sb_can_frame_t){ .id = 0x208, .dlc = 2, .data = { 0x04, 0x00 } });
    step_ms(&m, &app, 20);
    assert(m.gpio_out[SB_GPIO_OUT[7]] == 0);

    mock_hal_set_input_level(&m, 6, SB_IN_GND); /* press IN7 */
    step_ms(&m, &app, 40);
    mock_hal_set_input_level(&m, 6, SB_IN_OPEN);
    step_ms(&m, &app, 40);
    assert(m.gpio_out[SB_GPIO_OUT[7]] == 1);

    /* Drop High-Beam -> OUT8 drops immediately even though IN7 switch stays armed */
    mock_hal_push_can_rx(&m, &(sb_can_frame_t){ .id = 0x208, .dlc = 2, .data = { 0x00, 0x00 } });
    step_ms(&m, &app, 20);
    assert(m.gpio_out[SB_GPIO_OUT[7]] == 0);

    /* 3. Door open turns ON digital courtesy relay OUT10 */
    mock_hal_push_can_rx(&m, &(sb_can_frame_t){ .id = 0x2FA, .dlc = 4, .data = { 0x02, 0x00, 100, 0x00 } });
    step_ms(&m, &app, 20);
    assert(m.gpio_out[SB_GPIO_OUT[9]] == 1);

    /* 4. Manual Force ON / Force OFF override (BLE/WebUI) and release back to Auto */
    sb_app_set_manual_output(&app, 1, true, true);
    step_ms(&m, &app, 20);
    assert(m.gpio_out[SB_GPIO_OUT[1]] == 1);

    sb_app_set_manual_output(&app, 9, true, false); /* Force OFF OUT10 while door is still open */
    step_ms(&m, &app, 20);
    assert(m.gpio_out[SB_GPIO_OUT[9]] == 0);

    sb_app_set_manual_output(&app, 1, false, false);
    sb_app_set_manual_output(&app, 9, false, false);
    step_ms(&m, &app, 20);
    assert(m.gpio_out[SB_GPIO_OUT[1]] == 0);
    assert(m.gpio_out[SB_GPIO_OUT[9]] == 1);

    printf("test_rules_outputs: PASS\n");
    return 0;
}
