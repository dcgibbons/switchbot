#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "sb_hal.h"
#include "sb_types.h"

#define MOCK_CAN_QUEUE_CAP 64

typedef struct {
    uint32_t         time_ms;
    uint16_t         vbatt_mv;         /* Vehicle J1 battery voltage (e.g. 12600 or 6000 crank) */
    uint16_t         ign_term_mv;      /* J11.9 IGN terminal voltage (e.g. 12600 or 0) */
    int16_t          die_temp_c10;     /* ESP32-S3 die temp in tenths of C */

    /* Universal Inputs IN1..IN8 logical state */
    sb_input_level_t in_drive[SB_NUM_INPUTS];

    /* Simulated GPIO Outputs */
    int              gpio_out[64];

    /* CAN RX Queue */
    sb_can_frame_t   rx_q[MOCK_CAN_QUEUE_CAP];
    size_t           rx_head, rx_tail, rx_len;

    /* Captured RGB Pixel Buffers */
    sb_rgb_color_t   rgb_pixels[SB_NUM_RGB_ZONES][SB_MAX_RGB_LEDS];
    size_t           rgb_counts[SB_NUM_RGB_ZONES];

    /* Sleep & PWON Verification Telemetry */
    bool             pwon_cleared_observed;
    bool             sleep_entered;
    uint32_t         sleep_count;
    bool             sleep_wake_ign_high;
    bool             sleep_wake_can_rx_low;
    int              bias_en_n_at_sleep;
    int              can_en_at_sleep;
    bool             all_outputs_zero_at_sleep;

    /* Simulated NVS storage (in-memory + optional local file backing) */
    uint8_t          storage_buf[8192];
    size_t           storage_len;
    char             storage_path[256];
} mock_hal_state_t;

void mock_hal_init(mock_hal_state_t *m, sb_hal_t *hal);
void mock_hal_set_storage_file(mock_hal_state_t *m, const char *path);
void mock_hal_advance_ms(mock_hal_state_t *m, uint32_t delta_ms);
void mock_hal_set_input_level(mock_hal_state_t *m, uint8_t ch, sb_input_level_t lvl);
bool mock_hal_push_can_rx(mock_hal_state_t *m, const sb_can_frame_t *frame);
void mock_hal_wake_reset(mock_hal_state_t *m);
