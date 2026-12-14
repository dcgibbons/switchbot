#include "hal_esp32s3.h"
#include "ble_gatt_esp32.h"
#include "console_esp32.h"
#include "sb_pins.h"
#include "web_server_esp32.h"
#include "wifi_ap_esp32.h"

#include <string.h>
#include "driver/gpio.h"
#include "driver/rmt_encoder.h"
#include "driver/rmt_tx.h"
#include "driver/rtc_io.h"
#include "driver/temperature_sensor.h"
#include "driver/twai.h"
#include "esp_adc/adc_cali.h"
#include "esp_adc/adc_cali_scheme.h"
#include "esp_adc/adc_oneshot.h"
#include "esp_attr.h"
#include "esp_log.h"
#include "esp_rom_sys.h"
#include "esp_sleep.h"
#include "esp_timer.h"
#include "nvs.h"

static const char *TAG = "sb_hal";

typedef enum {
    TEMP_RANGE_LOW = 0,  /* -40 .. +20 C */
    TEMP_RANGE_MID,      /* -10 .. +80 C */
    TEMP_RANGE_HIGH,     /* +50 .. +125 C */
} esp_temp_range_t;

typedef struct {
    SemaphoreHandle_t         app_mutex;
    adc_oneshot_unit_handle_t adc1;
    adc_cali_handle_t         cali;
    temperature_sensor_handle_t temp_sensor;
    esp_temp_range_t          temp_range;
    rmt_channel_handle_t      rmt_ch[SB_NUM_RGB_ZONES];
    rmt_encoder_handle_t      rgb_enc[SB_NUM_RGB_ZONES];
    bool                      rmt_ready[SB_NUM_RGB_ZONES];
    uint8_t                   rgb_grb[SB_NUM_RGB_ZONES][SB_MAX_RGB_LEDS * 3];
    bool                      twai_started;
    uint32_t                  last_bus_recovery_ms;
} esp_hal_ctx_t;

static esp_hal_ctx_t s_ctx;

/* WS2812B 10 MHz RMT simple encoder (T0H=400ns, T0L=900ns, T1H=900ns, T1L=400ns + 280us LOW reset) */
static size_t IRAM_ATTR ws2812_encode_cb(const void *data, size_t data_size, size_t symbols_written,
                                         size_t symbols_free, rmt_symbol_word_t *symbols, bool *done, void *arg) {
    (void)arg;
    static const DRAM_ATTR rmt_symbol_word_t bit0 = { .level0 = 1, .duration0 = 4, .level1 = 0, .duration1 = 9 };
    static const DRAM_ATTR rmt_symbol_word_t bit1 = { .level0 = 1, .duration0 = 9, .level1 = 0, .duration1 = 4 };
    static const DRAM_ATTR rmt_symbol_word_t rst  = { .level0 = 0, .duration0 = 2800, .level1 = 0, .duration1 = 0 };

    const uint8_t *bytes = (const uint8_t *)data;
    size_t total_bits = data_size * 8U;
    size_t out = 0;

    while (symbols_written < total_bits && out < symbols_free) {
        size_t byte_pos = symbols_written >> 3;
        size_t bit_pos  = symbols_written & 7U;
        uint8_t b = bytes[byte_pos];
        symbols[out++] = (b & (0x80U >> bit_pos)) ? bit1 : bit0;
        symbols_written++;
    }

    if (symbols_written >= total_bits && out < symbols_free) {
        symbols[out++] = rst;
        *done = true;
    } else {
        *done = false;
    }
    return out;
}

static uint32_t esp_now_ms(void *ctx) {
    (void)ctx;
    return (uint32_t)(esp_timer_get_time() / 1000ULL);
}

static void esp_gpio_write(void *ctx, int pin, int level) {
    esp_hal_ctx_t *c = (esp_hal_ctx_t *)ctx;
    if (pin == SB_GPIO_BIAS_EN_N && level != 0) {
        /* Wait for any pending RMT all-off frame before Q12 tri-states RGB outputs */
        for (int z = 0; z < SB_NUM_RGB_ZONES; z++) {
            if (c->rmt_ready[z]) {
                rmt_tx_wait_all_done(c->rmt_ch[z], pdMS_TO_TICKS(20));
            }
        }
    }
    gpio_set_level((gpio_num_t)pin, level ? 1 : 0);
}

static int esp_adc_read_mv(void *ctx, int gpio) {
    esp_hal_ctx_t *c = (esp_hal_ctx_t *)ctx;
    adc_channel_t ch;
    switch (gpio) {
    case SB_GPIO_VBATT_ADC: ch = ADC_CHANNEL_0; break; /* GPIO1 */
    case SB_GPIO_MUX_COM:   ch = ADC_CHANNEL_3; break; /* GPIO4 */
    case SB_GPIO_IGN_SENSE: ch = ADC_CHANNEL_4; break; /* GPIO5 */
    default: return 0;
    }
    int raw = 0, mv = 0;
    if (adc_oneshot_read(c->adc1, ch, &raw) == ESP_OK) {
        if (c->cali) {
            adc_cali_raw_to_voltage(c->cali, raw, &mv);
        } else {
            mv = (raw * 3300) / 4095;
        }
    }
    return mv;
}

static bool configure_temp_sensor_range(esp_hal_ctx_t *c, esp_temp_range_t range) {
    if (c->temp_sensor) {
        temperature_sensor_disable(c->temp_sensor);
        temperature_sensor_uninstall(c->temp_sensor);
        c->temp_sensor = NULL;
    }
    temperature_sensor_config_t cfg = (range == TEMP_RANGE_LOW)
        ? TEMPERATURE_SENSOR_CONFIG_DEFAULT(-40, 20)
        : (range == TEMP_RANGE_HIGH)
            ? TEMPERATURE_SENSOR_CONFIG_DEFAULT(50, 125)
            : TEMPERATURE_SENSOR_CONFIG_DEFAULT(-10, 80);
    if (temperature_sensor_install(&cfg, &c->temp_sensor) == ESP_OK &&
        temperature_sensor_enable(c->temp_sensor) == ESP_OK) {
        c->temp_range = range;
        return true;
    }
    if (c->temp_sensor) {
        temperature_sensor_uninstall(c->temp_sensor);
        c->temp_sensor = NULL;
    }
    return false;
}

static int16_t esp_read_die_temp_c10(void *ctx) {
    esp_hal_ctx_t *c = (esp_hal_ctx_t *)ctx;
    float t = 105.0f; /* Fail-safe high if all ranges fail */
    esp_err_t err = c->temp_sensor ? temperature_sensor_get_celsius(c->temp_sensor, &t) : ESP_ERR_INVALID_STATE;
    if (err != ESP_OK) {
        /* Cold start (< -10C) or hot start (> +80C) can be outside current DAC range; probe all ranges */
        const esp_temp_range_t order[3] = { TEMP_RANGE_LOW, TEMP_RANGE_HIGH, TEMP_RANGE_MID };
        esp_temp_range_t orig = c->temp_range;
        bool had_sensor = (c->temp_sensor != NULL);
        for (int i = 0; i < 3; i++) {
            if (had_sensor && order[i] == orig) {
                continue;
            }
            if (configure_temp_sensor_range(c, order[i]) &&
                temperature_sensor_get_celsius(c->temp_sensor, &t) == ESP_OK) {
                return (int16_t)(t * 10.0f);
            }
        }
        return 1050;
    }

    esp_temp_range_t next = c->temp_range;
    if (c->temp_range == TEMP_RANGE_LOW && t > 12.0f) {
        next = TEMP_RANGE_MID;
    } else if (c->temp_range == TEMP_RANGE_MID) {
        if (t < -2.0f)      next = TEMP_RANGE_LOW;
        else if (t > 72.0f) next = TEMP_RANGE_HIGH;
    } else if (c->temp_range == TEMP_RANGE_HIGH && t < 58.0f) {
        next = TEMP_RANGE_MID;
    }

    if (next != c->temp_range) {
        if (!configure_temp_sensor_range(c, next) ||
            temperature_sensor_get_celsius(c->temp_sensor, &t) != ESP_OK) {
            return 1050;
        }
    }
    return (int16_t)(t * 10.0f);
}

static bool esp_can_rx(void *ctx, sb_can_frame_t *out) {
    esp_hal_ctx_t *c = (esp_hal_ctx_t *)ctx;
    if (!c->twai_started || out == NULL) {
        return false;
    }
    twai_message_t msg;
    if (twai_receive(&msg, 0) == ESP_OK) {
        out->id       = msg.identifier;
        out->dlc      = (msg.data_length_code > 8) ? 8 : msg.data_length_code;
        out->extended = msg.extd;
        out->rtr      = msg.rtr;
        memcpy(out->data, msg.data, out->dlc);
        return true;
    }

    twai_status_info_t st;
    if (twai_get_status_info(&st) == ESP_OK) {
        uint32_t now = esp_now_ms(ctx);
        if (st.state == TWAI_STATE_BUS_OFF &&
            (uint32_t)(now - c->last_bus_recovery_ms) >= 500U) {
            c->last_bus_recovery_ms = now;
            ESP_LOGW(TAG, "TWAI bus-off; initiating recovery");
            twai_initiate_recovery();
        } else if (st.state == TWAI_STATE_STOPPED) {
            twai_start();
        }
    }
    return false;
}

static void esp_rgb_write(void *ctx, int zone, const sb_rgb_color_t *pixels, size_t count) {
    esp_hal_ctx_t *c = (esp_hal_ctx_t *)ctx;
    if (zone < 0 || zone >= SB_NUM_RGB_ZONES || !c->rmt_ready[zone] || !pixels || count == 0) {
        return;
    }
    /* Wait for prior async frame before mutating persistent zone buffer */
    rmt_tx_wait_all_done(c->rmt_ch[zone], pdMS_TO_TICKS(20));

    size_t n = (count > SB_MAX_RGB_LEDS) ? SB_MAX_RGB_LEDS : count;
    uint8_t *grb = c->rgb_grb[zone];
    for (size_t i = 0; i < n; i++) {
        grb[i * 3 + 0] = pixels[i].g;
        grb[i * 3 + 1] = pixels[i].r;
        grb[i * 3 + 2] = pixels[i].b;
    }
    rmt_transmit_config_t tx_cfg = { .loop_count = 0 };
    rmt_transmit(c->rmt_ch[zone], c->rgb_enc[zone], grb, n * 3U, &tx_cfg);
}

static void configure_rtc_wake_pin(int pin) {
    gpio_num_t g = (gpio_num_t)pin;
    rtc_gpio_init(g);
    rtc_gpio_set_direction(g, RTC_GPIO_MODE_INPUT_ONLY);
    rtc_gpio_pullup_dis(g);
    rtc_gpio_pulldown_dis(g);
}

static void esp_enter_deep_sleep(void *ctx, bool wake_ign_high, bool wake_can_rx_low) {
    esp_hal_ctx_t *c = (esp_hal_ctx_t *)ctx;

    /* Gate web, BLE, and console and release app_mutex before stopping radios to break AB-BA deadlocks */
    sb_web_server_begin_shutdown();
    sb_ble_gatt_begin_shutdown();
    sb_console_begin_shutdown();
    if (c->app_mutex != NULL) {
        xSemaphoreGive(c->app_mutex);
    }
    sb_wifi_ap_stop();
    sb_ble_gatt_stop();
    /* Re-acquire app_mutex to drain any in-flight console/NVS command before peripheral teardown */
    if (c->app_mutex != NULL) {
        (void)xSemaphoreTake(c->app_mutex, pdMS_TO_TICKS(500));
    }

    for (int z = 0; z < SB_NUM_RGB_ZONES; z++) {
        if (c->rmt_ready[z]) {
            rmt_tx_wait_all_done(c->rmt_ch[z], pdMS_TO_TICKS(20));
            rmt_disable(c->rmt_ch[z]);
        }
    }

    if (c->twai_started) {
        twai_stop();
        twai_driver_uninstall();
        c->twai_started = false;
    }
    if (c->adc1) {
        adc_oneshot_del_unit(c->adc1);
        c->adc1 = NULL;
    }
    if (c->temp_sensor) {
        temperature_sensor_disable(c->temp_sensor);
        temperature_sensor_uninstall(c->temp_sensor);
        c->temp_sensor = NULL;
    }

    esp_sleep_disable_wakeup_source(ESP_SLEEP_WAKEUP_ALL);
    if (wake_can_rx_low) {
        configure_rtc_wake_pin(SB_GPIO_CAN_RX);
        esp_sleep_enable_ext0_wakeup((gpio_num_t)SB_GPIO_CAN_RX, 0);
    }
    if (wake_ign_high) {
        configure_rtc_wake_pin(SB_GPIO_IGN_SENSE);
        esp_sleep_enable_ext1_wakeup(1ULL << SB_GPIO_IGN_SENSE, ESP_EXT1_WAKEUP_ANY_HIGH);
    }
    ESP_LOGI(TAG, "Entering deep sleep (wake IGN=%d, CAN_RX=%d)", wake_ign_high, wake_can_rx_low);
    esp_deep_sleep_start();
}

static bool esp_storage_read(void *ctx, void *buf, size_t max_len, size_t *out_len) {
    (void)ctx;
    if (buf == NULL || max_len == 0) {
        return false;
    }
    nvs_handle_t h = 0;
    if (nvs_open("switchbot", NVS_READONLY, &h) != ESP_OK) {
        return false;
    }
    size_t sz = max_len;
    esp_err_t err = nvs_get_blob(h, "cfg_v1", buf, &sz);
    nvs_close(h);
    if (err != ESP_OK) {
        return false;
    }
    if (out_len != NULL) {
        *out_len = sz;
    }
    return true;
}

static bool esp_storage_write(void *ctx, const void *buf, size_t len) {
    (void)ctx;
    if (buf == NULL || len == 0) {
        return false;
    }
    nvs_handle_t h = 0;
    if (nvs_open("switchbot", NVS_READWRITE, &h) != ESP_OK) {
        return false;
    }
    esp_err_t err = nvs_set_blob(h, "cfg_v1", buf, len);
    if (err == ESP_OK) {
        err = nvs_commit(h);
    }
    nvs_close(h);
    return err == ESP_OK;
}

static bool esp_storage_erase(void *ctx) {
    (void)ctx;
    nvs_handle_t h = 0;
    if (nvs_open("switchbot", NVS_READWRITE, &h) != ESP_OK) {
        return false;
    }
    esp_err_t err = nvs_erase_key(h, "cfg_v1");
    if (err == ESP_ERR_NVS_NOT_FOUND) {
        err = ESP_OK;
    }
    if (err == ESP_OK) {
        err = nvs_commit(h);
    }
    nvs_close(h);
    return err == ESP_OK;
}

void sb_hal_esp32s3_init(sb_hal_t *hal, SemaphoreHandle_t app_mutex) {
    memset(&s_ctx, 0, sizeof(s_ctx));
    s_ctx.app_mutex = app_mutex;

    /* Detach RTC IO mux from wake pins after deep-sleep wake before TWAI/ADC setup */
    rtc_gpio_deinit((gpio_num_t)SB_GPIO_CAN_RX);
    rtc_gpio_deinit((gpio_num_t)SB_GPIO_IGN_SENSE);

    /* Output GPIOs */
    uint64_t out_mask = (1ULL << SB_GPIO_BIAS_EN_N) | (1ULL << SB_GPIO_CAN_EN) |
                        (1ULL << SB_GPIO_LED_CAN_N) | (1ULL << SB_GPIO_LED_HB_N) |
                        (1ULL << SB_GPIO_MUX_S0) | (1ULL << SB_GPIO_MUX_S1) |
                        (1ULL << SB_GPIO_MUX_S2);
    for (int i = 0; i < SB_NUM_OUTPUTS; i++) {
        out_mask |= (1ULL << SB_GPIO_OUT[i]);
    }
    gpio_config_t io_out = {
        .pin_bit_mask = out_mask,
        .mode = GPIO_MODE_OUTPUT,
        .pull_up_en = GPIO_PULLUP_DISABLE,
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type = GPIO_INTR_DISABLE,
    };
    gpio_config(&io_out);
    for (int i = 0; i < SB_NUM_OUTPUTS; i++) {
        gpio_set_level((gpio_num_t)SB_GPIO_OUT[i], 0);
    }
    /* Power bias rail + clear TJA1055T/3 PWON latch before starting TWAI */
    gpio_set_level((gpio_num_t)SB_GPIO_BIAS_EN_N, 0);
    gpio_set_level((gpio_num_t)SB_GPIO_CAN_EN, 1);
    esp_rom_delay_us(100);

    /* ADC1 + Curve-Fitting Calibration */
    adc_oneshot_unit_init_cfg_t ucfg = { .unit_id = ADC_UNIT_1 };
    adc_oneshot_new_unit(&ucfg, &s_ctx.adc1);
    adc_oneshot_chan_cfg_t ch_cfg = { .bitwidth = ADC_BITWIDTH_12, .atten = ADC_ATTEN_DB_12 };
    adc_oneshot_config_channel(s_ctx.adc1, ADC_CHANNEL_0, &ch_cfg);
    adc_oneshot_config_channel(s_ctx.adc1, ADC_CHANNEL_3, &ch_cfg);
    adc_oneshot_config_channel(s_ctx.adc1, ADC_CHANNEL_4, &ch_cfg);

    adc_cali_curve_fitting_config_t cal_cfg = {
        .unit_id = ADC_UNIT_1,
        .atten = ADC_ATTEN_DB_12,
        .bitwidth = ADC_BITWIDTH_12,
    };
    adc_cali_create_scheme_curve_fitting(&cal_cfg, &s_ctx.cali);

    /* Internal Temp Sensor: start in (-10, 80) C, auto-ranging -40..+125 C */
    configure_temp_sensor_range(&s_ctx, TEMP_RANGE_MID);

    /* TWAI 125 kbps CAN-IHS (listen-only + 32-frame RX queue) */
    twai_general_config_t g_cfg = TWAI_GENERAL_CONFIG_DEFAULT(
        (gpio_num_t)SB_GPIO_CAN_TX, (gpio_num_t)SB_GPIO_CAN_RX, TWAI_MODE_LISTEN_ONLY);
    g_cfg.rx_queue_len = 32;
    twai_timing_config_t  t_cfg = TWAI_TIMING_CONFIG_125KBITS();
    twai_filter_config_t  f_cfg = TWAI_FILTER_CONFIG_ACCEPT_ALL();
    if (twai_driver_install(&g_cfg, &t_cfg, &f_cfg) == ESP_OK && twai_start() == ESP_OK) {
        s_ctx.twai_started = true;
    }

    /* RMT WS2812B TX for RGB1 (GPIO43) & RGB2 (GPIO44) — 48-symbol ESP32-S3 HW blocks */
    const int rgb_gpios[SB_NUM_RGB_ZONES] = { SB_GPIO_RGB1_DATA, SB_GPIO_RGB2_DATA };
    for (int z = 0; z < SB_NUM_RGB_ZONES; z++) {
        rmt_tx_channel_config_t rcfg = {
            .gpio_num = rgb_gpios[z],
            .clk_src = RMT_CLK_SRC_DEFAULT,
            .resolution_hz = 10000000,
            .mem_block_symbols = 48,
            .trans_queue_depth = 2,
        };
        rmt_simple_encoder_config_t ecfg = {
            .callback = ws2812_encode_cb,
            .min_chunk_size = 24,
        };
        if (rmt_new_tx_channel(&rcfg, &s_ctx.rmt_ch[z]) == ESP_OK &&
            rmt_new_simple_encoder(&ecfg, &s_ctx.rgb_enc[z]) == ESP_OK &&
            rmt_enable(s_ctx.rmt_ch[z]) == ESP_OK) {
            s_ctx.rmt_ready[z] = true;
        } else {
            ESP_LOGE(TAG, "Failed to init RMT RGB zone %d", z);
        }
    }

    *hal = (sb_hal_t){
        .ctx              = &s_ctx,
        .now_ms           = esp_now_ms,
        .gpio_write       = esp_gpio_write,
        .adc_read_mv      = esp_adc_read_mv,
        .read_die_temp_c10= esp_read_die_temp_c10,
        .can_rx           = esp_can_rx,
        .rgb_write        = esp_rgb_write,
        .enter_deep_sleep = esp_enter_deep_sleep,
        .storage_read     = esp_storage_read,
        .storage_write    = esp_storage_write,
        .storage_erase    = esp_storage_erase,
    };
}
