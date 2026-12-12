# SwitchBot v1.0

**Smart Automotive Power Distribution Module (PDM)** designed for engine-bay mounting in a **Jeep Wrangler JK** (and general 12V vehicles).

## Capabilities

* **8× Solid-State High-Side Outputs (PROFET):** 6× 15A nominal (`BTS7004-1EPP`) + 2× 25–30A nominal (`BTS50015-1TAD`), supporting PWM dimming/strobe, soft-start, per-channel current sensing, and resettable electronic fault protection.
* **8× Universal Tri-State Inputs + Ignition Wake:** Auto-detects Open, GND (e.g., Alpine KAC-001 8-channel controller), +5V, and +12V switches, plus a dedicated Ignition/ACC wake line.
* **Jeep Wrangler JK CAN-IHS Integration:** 125 kbps Classic CAN (`TCAN1044VDRQ1`) with wake-up pattern (WUP) support to trigger accessories from high beams, ignition state, reverse, or doors.
* **RGB Lighting & Shows:** 2× protected 5V level-shifted addressable data channels (for 12V WS2815 whips/strips or 5V WS2812B/SK6812) + 1× 4-channel analog 12V RGBW low-side PWM zone (rock lights/underbody).
* **Wireless & OTA:** `ESP32-S3-WROOM-1-N16R8` with BLE 5 (phone app control & telemetry), on-demand Wi-Fi AP web fallback, and safe dual-partition OTA updates over BLE, Wi-Fi, or USB-C.
* **Power & Battery Protection:** Smart sleep with configurable Camp Mode timeout, RTC wake on Ignition / CAN WUP / switch press, and automatic 11.8V low-voltage cutoff.
* **Full Visual & Telemetry Diagnostics:** Clear-lid IP67 polycarbonate enclosure exposing per-channel Green hardware-truth ON LEDs, Red fault LEDs, Amber input LEDs, and system LEDs, plus live per-channel Amps, `VBATT`, temperature, and persistent NVS fault log.

## Repository Layout

* [docs/SPECIFICATION.md](docs/SPECIFICATION.md) — Locked Rev A hardware & firmware architecture, pinout, and power budget
* [docs/BOM.csv](docs/BOM.csv) — Preliminary JLCPCB turnkey BOM
* [hardware/](hardware/README.md) — KiCad 9 schematic, 4-layer 1oz PCB layout, and manufacturing outputs
* [firmware/](firmware/README.md) — ESP-IDF (C/C++) firmware (NimBLE, TWAI CAN, RMT/LEDC RGB, rule engine, OTA)
* [app/](app/README.md) — Companion mobile BLE app
