#include "mock_hal.h"
#include "sb_can_jk.h"
#include <assert.h>
#include <stdio.h>

static uint32_t g_sniff_count = 0;
static void test_sniffer(void *ctx, const sb_can_frame_t *f, uint32_t now_ms) {
    (void)ctx;
    (void)f;
    (void)now_ms;
    g_sniff_count++;
}

int main(void) {
    mock_hal_state_t m;
    sb_hal_t hal;
    mock_hal_init(&m, &hal);

    sb_can_jk_ctx_t can;
    sb_can_jk_init(&can, NULL);
    sb_can_jk_set_sniffer(&can, test_sniffer, NULL);

    /* 1. Feed Jeep JK CAN-IHS frames: IGN (0x210), High Beam (0x208), Reverse (0x214), Doors+Dimmer (0x2FA) */
    mock_hal_push_can_rx(&m, &(sb_can_frame_t){ .id = 0x210, .dlc = 2, .data = { 0x03, 0x00 } });
    mock_hal_push_can_rx(&m, &(sb_can_frame_t){ .id = 0x208, .dlc = 2, .data = { 0x04, 0x00 } });
    mock_hal_push_can_rx(&m, &(sb_can_frame_t){ .id = 0x214, .dlc = 2, .data = { 0x10, 0x00 } });
    mock_hal_push_can_rx(&m, &(sb_can_frame_t){ .id = 0x2FA, .dlc = 4, .data = { 0x01, 0x01, 100, 0x00 } });

    sb_can_jk_poll(&can, &hal, m.time_ms);
    assert(g_sniff_count == 4);
    assert(can.state.bus_active);
    assert(can.state.ign_run && can.state.ign_acc);
    assert(can.state.high_beam);
    assert(can.state.reverse);
    assert(can.state.door_driver && can.state.any_door_open);
    assert(can.state.park_brake);
    assert(can.state.dimmer_pct == 50); /* 100 / 200 */

    /* 2. Bus idle timeout clears bus_active & transient safety flags */
    mock_hal_advance_ms(&m, 1600);
    sb_can_jk_poll(&can, &hal, m.time_ms);
    assert(!can.state.bus_active);
    assert(!can.state.reverse);
    assert(!can.state.high_beam);
    assert(!can.state.ign_run);
    assert(!can.state.any_door_open);
    assert(!can.state.park_brake);

    /* 3. Custom profile override works cleanly */
    sb_can_jk_profile_t custom;
    sb_can_jk_default_profile(&custom);
    custom.sig_high_beam.id = 0x350;
    custom.sig_high_beam.byte_idx = 2;
    custom.sig_high_beam.mask = 0x80;
    custom.sig_high_beam.shift = 7;
    sb_can_jk_init(&can, &custom);

    mock_hal_push_can_rx(&m, &(sb_can_frame_t){ .id = 0x350, .dlc = 3, .data = { 0x00, 0x00, 0x80 } });
    sb_can_jk_poll(&can, &hal, m.time_ms);
    assert(can.state.high_beam);

    /* 4. Per-group timeout clears signal received at now_ms == 0 even while other frames keep bus active */
    mock_hal_init(&m, &hal);
    sb_can_jk_init(&can, NULL);
    assert(m.time_ms == 0);
    mock_hal_push_can_rx(&m, &(sb_can_frame_t){ .id = 0x214, .dlc = 2, .data = { 0x10, 0x00 } });
    sb_can_jk_poll(&can, &hal, m.time_ms);
    assert(can.state.reverse);

    mock_hal_advance_ms(&m, 1000);
    mock_hal_push_can_rx(&m, &(sb_can_frame_t){ .id = 0x210, .dlc = 2, .data = { 0x01, 0x00 } });
    sb_can_jk_poll(&can, &hal, m.time_ms);
    assert(can.state.reverse && can.state.bus_active);

    mock_hal_advance_ms(&m, 600);
    mock_hal_push_can_rx(&m, &(sb_can_frame_t){ .id = 0x210, .dlc = 2, .data = { 0x01, 0x00 } });
    sb_can_jk_poll(&can, &hal, m.time_ms);
    assert(can.state.bus_active);
    assert(!can.state.reverse);

    printf("test_can_jk: PASS\n");
    return 0;
}
