# Firmware (ESP-IDF — Phase 3)

This directory will hold the ESP-IDF (C/C++) firmware targeting `ESP32-S3-WROOM-1-N16R8`:
- `io_scan_task`: 100 Hz ADC MUX scanning (`CD74HC4051` ×2) + `TCA9555` LED updates
- `rule_engine_task`: NVS-backed flexible input/CAN/BLE automation rules
- `can_task`: TWAI 125 kbps Jeep Wrangler JK CAN-IHS decoder & WUP handling
- `rgb_task`: RMT addressable RGB shows + LEDC 12V analog RGBW PWM
- `ble_task` & `wifi_web_task`: NimBLE GATT telemetry/control/OTA + on-demand Wi-Fi AP web fallback
- `power_mgmt_task`: Camp Mode, low-voltage cutoff, and deep sleep

See [docs/SPECIFICATION.md](../docs/SPECIFICATION.md) for pinout and partition requirements.
