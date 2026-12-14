#include "mock_hal.h"
#include "sb_pins.h"
#include <stdio.h>
#include <string.h>

static uint32_t mock_now_ms(void *ctx) {
    return ((const mock_hal_state_t *)ctx)->time_ms;
}

static void mock_gpio_write(void *ctx, int pin, int level) {
    mock_hal_state_t *m = (mock_hal_state_t *)ctx;
    if (pin >= 0 && pin < 64) {
        m->gpio_out[pin] = level ? 1 : 0;
        if (pin == SB_GPIO_CAN_EN && level) {
            m->pwon_cleared_observed = true;
        }
    }
}

static int level_to_adc_mv(sb_input_level_t lvl) {
    switch (lvl) {
    case SB_IN_GND:      return 1113; /* 1.6635V * 101k / 151k */
    case SB_IN_OPEN:     return 1664; /* 3.327V / 2 */
    case SB_IN_HIGH_5V:  return 2768; /* (1.6635/50 + 5.0/101) / (1/50 + 1/101) */
    case SB_IN_HIGH_12V: return 3050; /* ESP32-S3 ADC1 curve-fitted saturation ceiling (~3.05V) */
    }
    return 1664;
}

static int mock_adc_read_mv(void *ctx, int gpio) {
    const mock_hal_state_t *m = (const mock_hal_state_t *)ctx;
    if (gpio == SB_GPIO_VBATT_ADC) {
        if (m->vbatt_mv <= SB_VBATT_DIODE_DROP_MV) {
            return 0;
        }
        int v12_logic = (int)m->vbatt_mv - SB_VBATT_DIODE_DROP_MV;
        return (v12_logic * SB_VBATT_R_BOT_KOHM) / (SB_VBATT_R_TOP_KOHM + SB_VBATT_R_BOT_KOHM);
    }
    if (gpio == SB_GPIO_IGN_SENSE) {
        int mv = ((int)m->ign_term_mv * SB_IGN_R_BOT_KOHM) / (SB_IGN_R_TOP_KOHM + SB_IGN_R_BOT_KOHM);
        return mv > 3300 ? 3300 : mv;
    }
    if (gpio == SB_GPIO_MUX_COM) {
        int ch = ((m->gpio_out[SB_GPIO_MUX_S0] & 1) << 0) |
                 ((m->gpio_out[SB_GPIO_MUX_S1] & 1) << 1) |
                 ((m->gpio_out[SB_GPIO_MUX_S2] & 1) << 2);
        return level_to_adc_mv(m->in_drive[ch]);
    }
    return 0;
}

static int16_t mock_read_die_temp_c10(void *ctx) {
    return ((const mock_hal_state_t *)ctx)->die_temp_c10;
}

static bool mock_can_rx(void *ctx, sb_can_frame_t *out) {
    mock_hal_state_t *m = (mock_hal_state_t *)ctx;
    if (m->rx_len == 0 || out == NULL) {
        return false;
    }
    *out = m->rx_q[m->rx_head];
    m->rx_head = (m->rx_head + 1) % MOCK_CAN_QUEUE_CAP;
    m->rx_len--;
    return true;
}

static void mock_rgb_write(void *ctx, int zone, const sb_rgb_color_t *pixels, size_t count) {
    mock_hal_state_t *m = (mock_hal_state_t *)ctx;
    if (zone >= 0 && zone < SB_NUM_RGB_ZONES && pixels != NULL) {
        size_t n = (count > SB_MAX_RGB_LEDS) ? SB_MAX_RGB_LEDS : count;
        memcpy(m->rgb_pixels[zone], pixels, n * sizeof(sb_rgb_color_t));
        m->rgb_counts[zone] = n;
    }
}

static void mock_enter_deep_sleep(void *ctx, bool wake_ign_high, bool wake_can_rx_low) {
    mock_hal_state_t *m = (mock_hal_state_t *)ctx;
    m->sleep_entered         = true;
    m->sleep_count++;
    m->sleep_wake_ign_high   = wake_ign_high;
    m->sleep_wake_can_rx_low = wake_can_rx_low;
    m->bias_en_n_at_sleep    = m->gpio_out[SB_GPIO_BIAS_EN_N];
    m->can_en_at_sleep       = m->gpio_out[SB_GPIO_CAN_EN];
    m->all_outputs_zero_at_sleep = true;
    for (int i = 0; i < SB_NUM_OUTPUTS; i++) {
        if (m->gpio_out[SB_GPIO_OUT[i]] != 0) {
            m->all_outputs_zero_at_sleep = false;
        }
    }
}

static bool mock_storage_read(void *ctx, void *buf, size_t max_len, size_t *out_len) {
    mock_hal_state_t *m = (mock_hal_state_t *)ctx;
    if (m->storage_path[0] != '\0') {
        FILE *f = fopen(m->storage_path, "rb");
        if (f != NULL) {
            size_t n = fread(m->storage_buf, 1, sizeof(m->storage_buf), f);
            fclose(f);
            m->storage_len = n;
        }
    }
    if (m->storage_len == 0 || m->storage_len > max_len) {
        return false;
    }
    memcpy(buf, m->storage_buf, m->storage_len);
    if (out_len != NULL) {
        *out_len = m->storage_len;
    }
    return true;
}

static bool mock_storage_write(void *ctx, const void *buf, size_t len) {
    mock_hal_state_t *m = (mock_hal_state_t *)ctx;
    if (buf == NULL || len == 0 || len > sizeof(m->storage_buf)) {
        return false;
    }
    memcpy(m->storage_buf, buf, len);
    m->storage_len = len;
    if (m->storage_path[0] != '\0') {
        FILE *f = fopen(m->storage_path, "wb");
        if (f == NULL) {
            return false;
        }
        size_t written = fwrite(buf, 1, len, f);
        fclose(f);
        if (written != len) {
            return false;
        }
    }
    return true;
}

static bool mock_storage_erase(void *ctx) {
    mock_hal_state_t *m = (mock_hal_state_t *)ctx;
    memset(m->storage_buf, 0, sizeof(m->storage_buf));
    m->storage_len = 0;
    if (m->storage_path[0] != '\0') {
        (void)remove(m->storage_path);
    }
    return true;
}

void mock_hal_init(mock_hal_state_t *m, sb_hal_t *hal) {
    memset(m, 0, sizeof(*m));
    m->vbatt_mv     = 12600;
    m->ign_term_mv  = 12600;
    m->die_temp_c10 = 250; /* 25.0 C */
    m->gpio_out[SB_GPIO_BIAS_EN_N] = 1;
    m->gpio_out[SB_GPIO_LED_CAN_N] = 1;
    m->gpio_out[SB_GPIO_LED_HB_N]  = 1;

    *hal = (sb_hal_t){
        .ctx               = m,
        .now_ms            = mock_now_ms,
        .gpio_write        = mock_gpio_write,
        .adc_read_mv       = mock_adc_read_mv,
        .read_die_temp_c10 = mock_read_die_temp_c10,
        .can_rx            = mock_can_rx,
        .rgb_write         = mock_rgb_write,
        .enter_deep_sleep  = mock_enter_deep_sleep,
        .storage_read      = mock_storage_read,
        .storage_write     = mock_storage_write,
        .storage_erase     = mock_storage_erase,
    };
}

void mock_hal_set_storage_file(mock_hal_state_t *m, const char *path) {
    if (m == NULL) return;
    if (path == NULL) {
        m->storage_path[0] = '\0';
    } else {
        snprintf(m->storage_path, sizeof(m->storage_path), "%s", path);
    }
}

void mock_hal_advance_ms(mock_hal_state_t *m, uint32_t delta_ms) {
    m->time_ms += delta_ms;
}

void mock_hal_set_input_level(mock_hal_state_t *m, uint8_t ch, sb_input_level_t lvl) {
    if (ch < SB_NUM_INPUTS) {
        m->in_drive[ch] = lvl;
    }
}

bool mock_hal_push_can_rx(mock_hal_state_t *m, const sb_can_frame_t *frame) {
    if (m->rx_len >= MOCK_CAN_QUEUE_CAP || frame == NULL) {
        return false;
    }
    m->rx_q[m->rx_tail] = *frame;
    m->rx_tail = (m->rx_tail + 1) % MOCK_CAN_QUEUE_CAP;
    m->rx_len++;
    return true;
}

void mock_hal_wake_reset(mock_hal_state_t *m) {
    m->sleep_entered = false;
}
