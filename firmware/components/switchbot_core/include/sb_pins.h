#pragma once

#include <stdint.h>

/* SwitchBot v1.0 Rev C — Locked ESP32-S3-WROOM-1-N8 / N8R2 Pinout & Analog Constants */

#define SB_GPIO_BOOT_N       0
#define SB_GPIO_VBATT_ADC    1   /* ADC1_CH0: 470k/100k divider after D31 B360A-13-F */
#define SB_GPIO_CAN_RX       3   /* RTC_GPIO3: TJA1055T/3 RXD (5.1k PU to +3V3), low wake */
#define SB_GPIO_MUX_COM      4   /* ADC1_CH3: CD74HC4051M96 COM */
#define SB_GPIO_IGN_SENSE    5   /* ADC1_CH4 / RTC_GPIO5: 34k/22k divider, high wake */
#define SB_GPIO_BIAS_EN_N    7   /* Active-LOW sleep cutoff rail V_3V3_BIAS (Q11 + Q12) */

/* 10-Channel Low-Side SmartFET Outputs (via SN74AHCT125DR U16-U18 -> NCV8402ASTT1G Q1-Q10) */
#define SB_NUM_OUTPUTS       10
#define SB_GPIO_OUT1         10
#define SB_GPIO_OUT2         11
#define SB_GPIO_OUT3         12
#define SB_GPIO_OUT4         13
#define SB_GPIO_OUT5         14
#define SB_GPIO_OUT6         15
#define SB_GPIO_OUT7         16
#define SB_GPIO_OUT8         17
#define SB_GPIO_OUT9         18
#define SB_GPIO_OUT10        21

static const int SB_GPIO_OUT[SB_NUM_OUTPUTS] = {
    SB_GPIO_OUT1, SB_GPIO_OUT2, SB_GPIO_OUT3, SB_GPIO_OUT4, SB_GPIO_OUT5,
    SB_GPIO_OUT6, SB_GPIO_OUT7, SB_GPIO_OUT8, SB_GPIO_OUT9, SB_GPIO_OUT10,
};

/* CD74HC4051M96 8:1 Input MUX Select Lines (ch 0..7 -> IN1..IN8) */
#define SB_NUM_INPUTS        8
#define SB_GPIO_MUX_S0       38
#define SB_GPIO_MUX_S1       39
#define SB_GPIO_MUX_S2       40

/* CAN-IHS (TJA1055T/3/1J via U19), Side-View Status LEDs, and Addressable RGB (J13) */
#define SB_GPIO_CAN_EN       41  /* Driven HIGH to enter normal mode & clear TJA1055 PWON latch */
#define SB_GPIO_LED_CAN_N    42  /* Active-LOW Green side-view LED31 */
#define SB_GPIO_RGB1_DATA    43  /* RMT Ch0 -> J13 Pin 1 (5V short-proof) */
#define SB_GPIO_RGB2_DATA    44  /* RMT Ch1 -> J13 Pin 3 (5V short-proof) */
#define SB_GPIO_LED_HB_N     47  /* Active-LOW Amber side-view LED32 */
#define SB_GPIO_CAN_TX       48  /* TWAI TX -> TJA1055T/3 TXD via U19 */

#define SB_NUM_RGB_ZONES     2

/* Analog Divider Constants (Rev C Exact Values) */
#define SB_VBATT_R_TOP_KOHM      470
#define SB_VBATT_R_BOT_KOHM      100
#define SB_VBATT_DIODE_DROP_MV   450  /* D31 B360A-13-F nominal Vf at idle load */

#define SB_IGN_R_TOP_KOHM        34   /* R110 (1k) + R111 (33k) */
#define SB_IGN_R_BOT_KOHM        22   /* R112 (22k) */
#define SB_IGN_ON_MV             1800 /* ~4.58 V at IGN terminal */
#define SB_IGN_OFF_MV            1200 /* ~3.05 V at IGN terminal */

/* Universal Input Tri-State / Quad-Band Thresholds (1k+100k series + 100k/100k 3.327V bias + BAV99) */
#define SB_IN_GND_ENTER_MV       1320 /* Nominal GND = 1113 mV */
#define SB_IN_GND_EXIT_MV        1440
#define SB_IN_5V_ENTER_LOW_MV    2250 /* Nominal 5V  = 2768 mV */
#define SB_IN_5V_EXIT_LOW_MV     2120
#define SB_IN_12V_ENTER_MV       2930 /* Below ESP32-S3 ADC1 ~3050 mV saturation ceiling */
#define SB_IN_12V_EXIT_MV        2870
