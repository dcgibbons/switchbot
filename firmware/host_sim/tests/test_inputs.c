#include "mock_hal.h"
#include "sb_inputs.h"
#include <assert.h>
#include <stdio.h>

int main(void) {
    mock_hal_state_t m;
    sb_hal_t hal;
    mock_hal_init(&m, &hal);

    sb_inputs_ctx_t in;
    sb_inputs_init(&in);

    /* 1. Verify exact Rev C resistor divider classification across all 4 bands */
    assert(sb_inputs_classify_mv(1113, SB_IN_OPEN) == SB_IN_GND);
    assert(sb_inputs_classify_mv(1664, SB_IN_OPEN) == SB_IN_OPEN);
    assert(sb_inputs_classify_mv(2768, SB_IN_OPEN) == SB_IN_HIGH_5V);
    assert(sb_inputs_classify_mv(3300, SB_IN_OPEN) == SB_IN_HIGH_12V);

    /* 2. Verify Schmitt hysteresis resists boundary noise & no 5V/12V dead-zone */
    assert(sb_inputs_classify_mv(1380, SB_IN_GND) == SB_IN_GND);       /* between 1320..1440 */
    assert(sb_inputs_classify_mv(1450, SB_IN_GND) == SB_IN_OPEN);
    assert(sb_inputs_classify_mv(2900, SB_IN_OPEN) == SB_IN_HIGH_5V);
    assert(sb_inputs_classify_mv(2920, SB_IN_OPEN) == SB_IN_HIGH_5V);
    assert(sb_inputs_classify_mv(2920, SB_IN_HIGH_5V) == SB_IN_HIGH_5V);
    assert(sb_inputs_classify_mv(2930, SB_IN_OPEN) == SB_IN_HIGH_12V);
    assert(sb_inputs_classify_mv(3000, SB_IN_HIGH_12V) == SB_IN_HIGH_12V); /* > 2870 */
    assert(sb_inputs_classify_mv(2850, SB_IN_HIGH_12V) == SB_IN_HIGH_5V);  /* exits 12V into 5V band */
    assert(sb_inputs_classify_mv(2000, SB_IN_HIGH_5V) == SB_IN_OPEN);      /* exits 5V into OPEN */

    /* 3. Verify 30ms debounce blocks short 20ms glitches & latches valid 40ms press (Alpine KAC-001 GND-active) */
    mock_hal_set_input_level(&m, 0, SB_IN_GND);
    sb_inputs_scan(&in, &hal, m.time_ms);
    assert(!in.ch[0].active);

    mock_hal_advance_ms(&m, 20);
    sb_inputs_scan(&in, &hal, m.time_ms);
    assert(!in.ch[0].active); /* still < 30ms */

    /* Glitch ends at 20ms -> back to OPEN -> toggle must NOT fire */
    mock_hal_set_input_level(&m, 0, SB_IN_OPEN);
    mock_hal_advance_ms(&m, 10);
    sb_inputs_scan(&in, &hal, m.time_ms);
    assert(!in.ch[0].active);
    assert(!in.ch[0].toggle_state);

    /* Clean press: hold GND for 35ms */
    mock_hal_set_input_level(&m, 0, SB_IN_GND);
    sb_inputs_scan(&in, &hal, m.time_ms);
    mock_hal_advance_ms(&m, 35);
    sb_inputs_scan(&in, &hal, m.time_ms);
    assert(in.ch[0].active);
    assert(in.ch[0].rising_edge);
    assert(in.ch[0].toggle_state);
    assert(!in.ch[0].hold_active);

    /* Hold >= 700ms triggers hold_active */
    mock_hal_advance_ms(&m, 700);
    sb_inputs_scan(&in, &hal, m.time_ms);
    assert(in.ch[0].hold_active);

    /* Release -> wait 35ms -> active clears, toggle remains latched */
    mock_hal_set_input_level(&m, 0, SB_IN_OPEN);
    sb_inputs_scan(&in, &hal, m.time_ms);
    mock_hal_advance_ms(&m, 35);
    sb_inputs_scan(&in, &hal, m.time_ms);
    assert(!in.ch[0].active);
    assert(in.ch[0].falling_edge);
    assert(in.ch[0].toggle_state);

    /* 4. Verify 12V-active polarity & MUX isolation across all 8 channels (IN8 = ch 7) */
    sb_input_cfg_t c12 = { .polarity = SB_ACTIVE_12V, .debounce_ms = 30, .hold_ms = 700 };
    sb_inputs_set_cfg(&in, 7, &c12);
    mock_hal_set_input_level(&m, 7, SB_IN_HIGH_5V); /* 5V must NOT activate a 12V-only channel */
    sb_inputs_scan(&in, &hal, m.time_ms);
    mock_hal_advance_ms(&m, 40);
    sb_inputs_scan(&in, &hal, m.time_ms);
    assert(in.ch[7].debounced_level == SB_IN_HIGH_5V);
    assert(!in.ch[7].active);

    mock_hal_set_input_level(&m, 7, SB_IN_HIGH_12V);
    sb_inputs_scan(&in, &hal, m.time_ms);
    mock_hal_advance_ms(&m, 40);
    sb_inputs_scan(&in, &hal, m.time_ms);
    assert(in.ch[7].active);

    printf("test_inputs: PASS\n");
    return 0;
}
