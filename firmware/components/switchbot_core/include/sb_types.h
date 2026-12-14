#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "sb_pins.h"

#define SB_MAX_RULES         32
#define SB_MAX_RGB_LEDS      60
#define SB_CAN_DATA_LEN      8
#define SB_NAME_LEN          24

typedef enum {
    SB_IN_OPEN = 0,
    SB_IN_GND,
    SB_IN_HIGH_5V,
    SB_IN_HIGH_12V,
} sb_input_level_t;

typedef enum {
    SB_ACTIVE_GND = 0,      /* e.g. Alpine KAC-001 or chassis-grounded toggle */
    SB_ACTIVE_12V,
    SB_ACTIVE_5V,
    SB_ACTIVE_ANY_HIGH,     /* either 5V or 12V */
} sb_input_polarity_t;

typedef enum {
    SB_PWR_BOOT = 0,
    SB_PWR_ACTIVE,
    SB_PWR_CAMP_MODE,
    SB_PWR_SLEEP_PREP,
    SB_PWR_DEEP_SLEEP,
} sb_power_state_t;

typedef enum {
    SB_THERMAL_OK = 0,
    SB_THERMAL_WARN,        /* >= 90.0 C die */
    SB_THERMAL_SHED,        /* >= 95.0 C die: shed low-priority outputs */
    SB_THERMAL_SHUTDOWN,    /* >= 100.0 C die: all outputs off */
} sb_thermal_state_t;

typedef struct {
    uint32_t id;
    uint8_t  dlc;
    uint8_t  data[SB_CAN_DATA_LEN];
    bool     extended;
    bool     rtr;
} sb_can_frame_t;

typedef struct {
    bool     bus_active;
    bool     ign_run;
    bool     ign_acc;
    bool     high_beam;
    bool     reverse;
    bool     park_brake;
    bool     door_driver;
    bool     door_passenger;
    bool     door_rear_left;
    bool     door_rear_right;
    bool     door_tailgate;
    bool     any_door_open;
    uint8_t  dimmer_pct;    /* 0..100 instrument cluster / cabin dimmer */
    uint32_t last_rx_ms;
    uint32_t rx_count;
} sb_can_state_t;

typedef struct {
    uint8_t r;
    uint8_t g;
    uint8_t b;
} sb_rgb_color_t;

typedef enum {
    SB_RGB_OFF = 0,
    SB_RGB_SOLID,
    SB_RGB_COURTESY_FADE,   /* Smooth fade in/out controlled by door/courtesy state */
    SB_RGB_DIMMER_LINKED,   /* Scales solid color by JK CAN-IHS dash dimmer */
    SB_RGB_ROCK_LIGHT,      /* Warm white/amber utility illumination */
} sb_rgb_mode_t;

typedef enum {
    SB_TRIG_NONE = 0,
    SB_TRIG_IN_ACTIVE,      /* Input logical state (momentary/toggle depending on rule) */
    SB_TRIG_IN_TOGGLE,      /* Input toggle latch state */
    SB_TRIG_IN_HOLD,        /* Input held >= hold_ms */
    SB_TRIG_CAN_REVERSE,
    SB_TRIG_CAN_HIGH_BEAM,
    SB_TRIG_CAN_ANY_DOOR,
    SB_TRIG_CAN_IGN_RUN,
    SB_TRIG_CAN_PARK_BRAKE,
    SB_TRIG_IGN_ON,
} sb_trigger_kind_t;

typedef struct {
    bool              enabled;
    sb_trigger_kind_t primary;
    uint8_t           primary_ch;     /* 0..7 for input triggers */
    sb_trigger_kind_t interlock;      /* SB_TRIG_NONE if unused */
    uint8_t           interlock_ch;
    bool              require_ign;    /* Blocked in Camp Mode unless output camp_allowed & !require_ign */
    uint8_t           out_ch;         /* 0..9 */
} sb_rule_t;

typedef struct {
    bool     enabled;
    bool     camp_allowed;  /* Remains eligible during SB_PWR_CAMP_MODE */
    uint8_t  priority;      /* 0 (shed first under thermal/LVC) .. 3 (keep longest) */
    char     name[SB_NAME_LEN];
} sb_output_cfg_t;

typedef struct {
    char     ap_ssid[32];
    char     ap_pass[32];
    uint16_t idle_timeout_min; /* Default 10; 0 = disable auto-stop */
    bool     ap_on_boot;       /* Default true */
    uint32_t ble_passkey;      /* 6-digit MITM pairing passkey (0..999999, default 123456) */
} sb_wifi_cfg_t;

typedef struct {
    bool     camp_mode_enabled;
    uint32_t camp_timeout_ms;       /* Stay-alive duration after IGN off */
    uint32_t idle_sleep_delay_ms;   /* Grace period before deep sleep when Camp disabled */
    uint16_t lvc_cutoff_mv;         /* Default 11800 mV */
    uint16_t lvc_recover_mv;        /* Default 12600 mV */
    uint32_t lvc_debounce_ms;       /* Continuous below cutoff before trip (5000 ms) */
    uint32_t crank_blank_ms;        /* Blank LVC while IGN active during cranking (10000 ms) */
    int16_t  temp_warn_c10;         /* 900  = 90.0 C die */
    int16_t  temp_shed_c10;         /* 950  = 95.0 C die */
    int16_t  temp_shutdown_c10;     /* 1000 = 100.0 C die */
    int16_t  temp_hyst_c10;         /* 50   = 5.0 C */
} sb_power_cfg_t;

typedef struct {
    sb_power_state_t   power_state;
    sb_thermal_state_t thermal_state;
    uint16_t           vbatt_mv;
    bool               ign_on;
    bool               lvc_tripped;
    bool               bias_enabled;
    bool               can_enabled;
    bool               tja1055_pwon_cleared;
    int16_t            die_temp_c10;
    uint32_t           camp_remaining_ms;
    sb_input_level_t   in_level[SB_NUM_INPUTS];
    bool               in_active[SB_NUM_INPUTS];
    bool               in_toggle[SB_NUM_INPUTS];
    bool               out_on[SB_NUM_OUTPUTS];
    sb_can_state_t     can;
} sb_telemetry_t;
