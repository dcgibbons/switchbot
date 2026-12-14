# SwitchBot v1.0 Rev C Firmware (ESP-IDF v5 + Host Simulator)

Portable C11 firmware targeting **`ESP32-S3-WROOM-1-N8` / `ESP32-S3-WROOM-1-N8R2`** (`-40..+85 °C`), split cleanly between hardware-independent core logic and thin platform HAL adapters so everything can be built, unit-tested, and simulated natively on macOS before hardware arrives.

## Architecture

- [`components/switchbot_core/`](components/switchbot_core/) — Zero-IDF-dependency C11 core (`-Wall -Wextra -Werror`):
  - [`sb_pins.h`](components/switchbot_core/include/sb_pins.h) — Locked Rev C GPIOs, `CD74HC4051` MUX mapping, and resistor-divider constants (`VBATT`, `IGN`, `IN1–IN8`)
  - [`sb_inputs.c`](components/switchbot_core/src/sb_inputs.c) — 100 Hz 8-channel MUX scanning with Schmitt hysteresis, debounce, toggle latches, hold detection, and editable per-channel polarity/labels
  - [`sb_can_jk.c`](components/switchbot_core/src/sb_can_jk.c) — Jeep Wrangler JK `125 kbps` CAN-IHS profile decoder (Ignition, High Beams, Reverse, Doors, Park Brake, Dimmer) + bus timeout & raw sniffer hook
  - [`sb_power.c`](components/switchbot_core/src/sb_power.c) — `6.0 V` cranking ride-through, Camp Mode timer, LVC cutoff/hysteresis, `90/95/100 °C` die thermal protection, `TJA1055T/3` `PWON` clear, `V_3V3_BIAS` sleep cutoff, and `IGN` / `CAN_RX` wake
  - [`sb_outputs.c`](components/switchbot_core/src/sb_outputs.c) & [`sb_rules.c`](components/switchbot_core/src/sb_rules.c) — 10× digital ON/OFF SmartFET relay channels with dynamic rule CRUD, interlocks, custom names, shedding priorities, and Jeep JK defaults
  - [`sb_rgb.c`](components/switchbot_core/src/sb_rgb.c) — Dual-zone WS2812B renderer (`SOLID`, `COURTESY_FADE`, `DIMMER_LINKED`, `ROCK_LIGHT`)
  - [`sb_storage.c`](components/switchbot_core/src/sb_storage.c) — CRC32-verified NVS / file persistence (`sb_storage_save`, `sb_storage_load`, `sb_storage_factory_reset`)
  - [`sb_api.c`](components/switchbot_core/src/sb_api.c) — Zero-malloc JSON telemetry/rule serialization & command dispatch for HTTP + BLE GATT
  - [`sb_app.c`](components/switchbot_core/src/sb_app.c) — 100 Hz orchestration & `SYS_LED_CAN` / `SYS_LED_HB` status blink
- [`main/`](main/) — ESP-IDF v5.x FreeRTOS entry, ESP32-S3 HAL (`GPIO`, `ADC1`, `TWAI 125kbps` Listen-Only + recovery, `RMT WS2812B`, auto-ranging internal temp sensor `-30..+125 °C`, `nvs_flash`, deep sleep), on-demand Wi-Fi SoftAP w/ idle timeout ([`wifi_ap_esp32.c`](main/wifi_ap_esp32.c)), embedded HTTP server w/ OTA upload ([`web_server_esp32.c`](main/web_server_esp32.c)), MITM passkey NimBLE BLE GATT service ([`ble_gatt_esp32.c`](main/ble_gatt_esp32.c)), and USB-C bench console ([`console_esp32.c`](main/console_esp32.c))
- [`host_sim/`](host_sim/) — Native macOS circuit-accurate mock HAL, `7` automated CTest suites, interactive `switchbot_sim` CLI, and `switchbot_web` local HTTP Virtual Jeep Bench (file-backed NVS at `firmware/build_sim/switchbot_nvs.bin`)
- [`web/index.html`](web/index.html) — Self-contained single-file Web UI with live telemetry, custom channel naming, input polarity config, CAN-IHS raw sniffer & signal profile editor, Wi-Fi/OTA settings, full automation rule editor modal, and NVS Save/Reset controls

## HTTP & BLE Control API

- `GET /api/status` — Live power, thermal, LED, input, output, CAN, RGB, Wi-Fi, and NVS dirty/save-count JSON
- `GET /api/rules` — All configured automation rules
- `POST /api/output` — Manual Force ON/OFF override (`override`, `on`), `camp_allowed`, `priority` (`0..3`), `enabled`, `name`
- `POST /api/input` — Channel `name`, `polarity` (`GND`/`12V`/`5V`/`ANY_HIGH`), `debounce_ms`, `hold_ms`
- `POST /api/rgb` — Zone `mode`, RGB color, `brightness`, `camp_allowed`
- `POST /api/power` — `camp_enabled`, `camp_timeout_min`, `lvc_cutoff_mv`
- `POST /api/rule` — Create (`idx: -1`), edit (`idx: 0..N-1`), enable/disable, or delete (`delete: true`) rules
- `GET /api/can_log` — Recent raw CAN-IHS frame log (`SB_CAN_LOG_CAP=24`) + signal profile map
- `POST /api/can_profile` — Edit CAN-IHS bitmasks, IDs, dimmer byte, or bus timeout
- `POST /api/wifi` — Update SoftAP SSID, password, idle timeout (`0..120` min), and `ap_on_boot`
- `POST /api/ota` — Stream raw ESP32-S3 firmware `.bin` to next OTA partition and reboot (w/ rollback verification)
- `POST /api/save` — Commit config blob with CRC32 to NVS (`nvs_flash` / `switchbot_nvs.bin`)
- `POST /api/factory_reset` — Erase stored NVS blob and restore Jeep JK defaults
- **NimBLE GATT (`SwitchBot-RevC`, MITM Passkey default `123456`)** — Encrypted Telemetry (`READ|NOTIFY`), Rules Summary (`READ`), Command (`WRITE`, dispatching `{"cmd": "output"|"input"|"rgb"|"power"|"rule"|"can_profile"|"wifi"|"save"|"factory_reset"|"wifi_ap", ...}`)

## Run Native Host Tests & Virtual Bench (macOS)

```bash
cmake -S firmware/host_sim -B firmware/build_sim
cmake --build firmware/build_sim
ctest --test-dir firmware/build_sim --output-on-failure
./firmware/build_sim/switchbot_web 8080   # Open http://127.0.0.1:8080
```

## Build & Flash Real Hardware (ESP-IDF v5.x)

```bash
cd firmware
idf.py set-target esp32s3
idf.py build flash monitor
```

See [docs/SPECIFICATION.md](../docs/SPECIFICATION.md) for the complete Rev C pinout and circuit details.
