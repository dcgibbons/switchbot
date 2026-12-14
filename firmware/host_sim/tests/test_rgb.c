#include "mock_hal.h"
#include "sb_rgb.h"
#include <assert.h>
#include <stdio.h>

int main(void) {
    mock_hal_state_t m;
    sb_hal_t hal;
    mock_hal_init(&m, &hal);

    sb_rgb_ctx_t rgb;
    sb_rgb_init(&rgb);

    sb_can_state_t can = { .dimmer_pct = 100, .any_door_open = false };

    /* 1. Courtesy fade starts dark when doors are closed, ramps smoothly up when door opens */
    sb_rgb_step(&rgb, &hal, SB_PWR_ACTIVE, SB_THERMAL_OK, &can, 10);
    assert(m.rgb_pixels[0][0].r == 0 && m.rgb_pixels[0][0].g == 0);

    can.any_door_open = true;
    for (uint32_t t = 20; t <= 1200; t += 20) {
        sb_rgb_step(&rgb, &hal, SB_PWR_ACTIVE, SB_THERMAL_OK, &can, t);
    }
    assert(rgb.fade_level[0] == 255);
    assert(m.rgb_pixels[0][0].r == 255 && m.rgb_pixels[0][15].r == 255);

    /* 2. Dimmer-linked zone scales accurately */
    sb_rgb_set_zone_cfg(&rgb, 1, &(sb_rgb_zone_cfg_t){
        .mode = SB_RGB_DIMMER_LINKED,
        .color = { 200, 100, 50 },
        .led_count = 10,
        .brightness = 255,
        .camp_allowed = true,
    });
    can.dimmer_pct = 50;
    sb_rgb_step(&rgb, &hal, SB_PWR_ACTIVE, SB_THERMAL_OK, &can, 1220);
    assert(m.rgb_pixels[1][0].r >= 98 && m.rgb_pixels[1][0].r <= 102);

    /* 3. Thermal shutdown forces all RGB pixels OFF */
    sb_rgb_step(&rgb, &hal, SB_PWR_ACTIVE, SB_THERMAL_SHUTDOWN, &can, 1240);
    assert(m.rgb_pixels[0][0].r == 0 && m.rgb_pixels[0][0].g == 0 && m.rgb_pixels[0][0].b == 0);
    assert(m.rgb_pixels[1][0].r == 0 && m.rgb_pixels[1][0].g == 0 && m.rgb_pixels[1][0].b == 0);

    /* 4. Sleep prep / all off zeros all pixel buffers */
    sb_rgb_all_off(&rgb, &hal);
    for (int z = 0; z < SB_NUM_RGB_ZONES; z++) {
        assert(m.rgb_pixels[z][0].r == 0 && m.rgb_pixels[z][0].g == 0 && m.rgb_pixels[z][0].b == 0);
    }

    printf("test_rgb: PASS\n");
    return 0;
}
