# SwitchBot v1.0 — Locked Rev B Engineering Specification

**Target Vehicle:** Jeep Wrangler JK (2007–2018, primary CAN-IHS profile validated on 2011–2018 JK) and general 12V automotive systems  
**Mounting:** Compact engine-bay IP67 clear-lid polycarbonate enclosure (`Hammond 1554H2GYCL`, `180 × 120 × 60 mm`, direct plastic standoff mount)  
**Manufacturing:** KiCad 9, 4-layer FR-4 (`100.0 × 100.0 mm`, `JLC04161H-7628`, `1 oz` outer / `0.5 oz` inner copper with `B.Mask` bus-bar openings), JLCPCB Economic PCBA (`266` SMT: `228` Basic + `38` Extended across `19` lines, plus `12` hand/THT; optional `--standard-pcba` includes `U1` for `267` SMT / `11` THT)  
**Firmware Stack:** ESP-IDF (C/C++) on `ESP32-S3-WROOM-1-N8` (drop-in compatible w/ `N16R8`)

---

## 1. System Overview & Architecture

SwitchBot v1.0 Rev B is an 8-channel solid-state Smart Automotive Power Distribution Module (PDM) combining:
- **8 high-side solid-state outputs** (6× 15A + 2× 25–30A) with single-wire `+12V OUT` terminals, per-channel current telemetry, and resettable eFuse protection
- **8 universal tri-state inputs** (supporting Alpine KAC-001 open-drain GND triggers, +5V logic, and +12V switches) + dedicated Ignition/ACC wake
- **Jeep Wrangler JK CAN-IHS (125 kbps)** bus integration with deep-sleep Wake-Up Pattern (WUP)
- **2× addressable RGB data outputs** (consolidated `J13` 6-pos `3.81 mm` terminal) + **1× 4-channel 12V analog RGBW zone** (solid-state 7th `BTS7004-1EPP` eFuse + `4× AO3400A`)
- **BLE 5 + Wi-Fi AP web fallback** with dual-partition OTA rollback and JLCPCB-placed native SMD USB-C flashing/diagnostics

```mermaid
flowchart LR
    BATT["12V Battery (M6 Studs, 100A Ext Fuse)"] --> PROT["Load Dump TVS (SMDJ24CA) + Logic Fuse/SS36C"]
    PROT --> PWR["Collapsed Power: LMR36520 (5V_SYS) -> Q6/Q7 (5V_AUX) & SS34 OR -> SY8089A (3V3)"]
    PROT --> PROF["8x Infineon PROFETs: 6x BTS7004 (15A) + 2x BTS50015 (30A)"]
    PROF --> OUT["Single-Wire +12V OUT (J3 CH1-6, J4 CH7-8) + Green HW-Truth LEDs"]
    PROF -->|"IS Sense + RC"| MUX2["CD74HC4051 #2 (Current ADC)"]
    MUX2 -->|"GPIO2 (ADC1)"| MCU["ESP32-S3-WROOM-1-N8"]
    IN["8x Universal Inputs (KAC-001 / +5V / +12V) + IGN"] -->|"Biased Divider + BAV99"| MUX1["CD74HC4051 #1 (Input ADC)"]
    IN -->|"8x 1N4148WS + MCP6541"| MCU
    MUX1 -->|"GPIO1 (ADC1)"| MCU
    MCU <-->|"TWAI 125kbps"| CAN["TCAN1044VDRQ1 + PESD2CAN"]
    CAN <--> JK["Jeep JK CAN-IHS Bus"]
    MCU <-->|"SMD USB-C + USBLC6"| USB["USB-C Bench Flash / Serial"]
    MCU <-->|"SPI-like Shift Out"| EXP["2x 74HC595D (U17 FLT LEDs, U18 Sys LEDs + Enables)"]
    EXP --> LEDS["8x Fault LEDs + 4x Sys LEDs + Control Enables"]
    MCU -->|"RMT -> SN74AHCT1G125"| ARGB["2x Addressable RGB (J13 6-pos 5V Data)"]
    PROT -->|"BTS7004 U21 + 4x AO3400A"| RGBW["1x 12V Analog RGBW Zone (J15)"]
    MCU <-->|"BLE 5 / Wi-Fi AP"| APP["Mobile App & Web UI"]
```

---

## 2. Power Supply & Deep-Sleep Architecture

### 2.1 Main Power Bus (80–100A) & Reverse Polarity
- **Terminals:** M6 (`+12V_BATT`) and M6 (`GND`) brass/stainless studs on high-copper bus pours. Requires an **external 100A ANL/MIDI fuse** within 18 inches of the vehicle battery positive post. Single-wire `+12V OUT` terminals (`J3` for `CH1–CH6`, `J4` for `CH7–CH8`); accessories ground to vehicle chassis or `J2` M6 `GND` / external ground bus.
- **Load Dump Protection:** Heavy-duty bidirectional TVS (`SMDJ24CA`) placed directly across the M6 `+12V_BATT` and `GND` bus bars.
- **High-Current Reverse Polarity:** All Infineon PROFETs feature integrated `ReverSave™` reverse-battery protection paired with a shared logic/ground protection network (`150Ω` `R54` resistor + `SS36C` `D38` Schottky diode to `GND` on PROFET ground pins).

### 2.2 Logic Input Protection
- **Logic Rail Switching & ESD:** Logic rails tap `+12V_BATT` through a **1.1A resettable PTC fuse (`F1`, `1812L110/33MR`)**, a **60V/3A Schottky reverse-polarity diode (`D31`, `SS36C`)**, bulk/ceramic decoupling (`100µF/50V` electrolytic `C1` + `10µF/50V` X5R `C2/C4` + `100nF/50V` `C3/C5`).

### 2.3 Collapsed 2-IC Regulated Power Tree
- **Primary Buck (`U2`, `LMR36520ADDAR`):** Converts protected 12V directly to always-on **`V_5V_SYS`** (`5.17V`, `100k/24k` feedback, `L1 = SWPA6045S100MT`), directly feeding `TCAN1044VDRQ1` `VCC` (eliminating a separate CAN LDO and second HV buck).
- **Switched `V_5V_AUX` (`Q6/Q7`, `AO3400A + AO3401A`):** High-side P-FET `Q7` (`AO3401A`) with `100kΩ` gate pull-up to `V_5V_SYS` driven by N-FET `Q6` (`AO3400A`) gated by `LED_5V_EN` cleanly isolates the 5V addressable LED power rail in sleep with zero 3.3V-to-5V partial turn-on.
- **USB-C / 5V OR-ing & 3.3V Buck (`D36/D37` `SS34` + `U3` `SY8089AAAC`):** Dual `SS34` Schottky diodes OR `V_5V_SYS` and `USB_VBUS` into **`V_5V_OR`**, feeding `U3` (`SY8089AAAC`, `55 µA` Iq, `Vref = 0.6V`, `100k/22k` → **`3.327V`** `+3V3` rail, `L2 = SWPA4018S2R2MT`). Bench USB-C flashing powers logic cleanly without back-feeding 12V.

| Rail | Regulator / Switch | Input | Output | Domain / Role |
| :--- | :--- | :--- | :--- | :--- |
| **`V_5V_SYS`** | TI `LMR36520ADDAR` (65V, 2A Buck) | Protected 12V | 5.17V @ 2A | Always-on: `TCAN1044` `VCC`, `SY8089AAAC` input, `Q7` input |
| **`+3V3`** | Silergy `SY8089AAAC` (2A Sync Buck) | `V_5V_OR` (`V_5V_SYS` / `USB VBUS`) | 3.33V @ 2A | Always-on: `ESP32-S3`, `2× 74HC595D`, `2× CD74HC4051`, `TCAN1044` `VIO`, `MCP6541` |
| **`V_5V_AUX`** | `AO3401A` (`Q7`) + `AO3400A` (`Q6`) | `V_5V_SYS` (gated by `LED_5V_EN`) | 5.1V (switched) | `SN74AHCT1G125` buffers + `1.1A` PTC-fused `V_5V_LED` (`J13`) |

### 2.4 Smart Sleep (~81 µA True Deep-Sleep Draw), Camp Mode & LVC
- **Active Mode:** Awake whenever `IGN_SENSE` (`GPIO6`) is HIGH, CAN bus activity is present, or outputs are commanded ON.
- **Camp Mode:** Configurable post-key-off timer (default 30 min, configurable 0 min to 12 hours in NVS) keeps BLE advertising and outputs available when parked at camp.
- **Deep Sleep (~81 µA target board draw):**
  - Firmware disables `PROFET_DEN`, `LED_5V_EN` (`5V_AUX` off), and `RGBW_EN`, sets `CAN_STB` HIGH (`TCAN1044` Standby w/ WUP), and enters ESP32-S3 Deep Sleep.
  - **Micropower Wake Comparator (`U25` `MCP6541T-I/OT`, 600 nA):** `8× 1N4148WS` (`D64–D71`) diode-OR `IN1–IN8` into `WAKE_DIODE_OR` (`100kΩ` PU) compared against `1.055V` `WAKE_VREF` (`1MΩ / 470kΩ`), driving `GPIO7` (`INPUT_WAKE_N`) active-LOW.
  - **RTC Wake Sources:** `GPIO6` (`IGN_SENSE` active-HIGH), `GPIO9` (`CAN_RX` WUP pulse), `GPIO7` (`INPUT_WAKE_N` active-LOW).
- **Low-Voltage Cutoff (LVC):** Monitors `VBATT_SENSE` (`GPIO4`, `47kΩ / 10kΩ`). Sheds non-critical outputs below threshold (default **11.8 V** for **60 s**), logs fault, and enters deep sleep.

---

## 3. 8-Channel Solid-State Output Stage

### 3.1 Channel Allocation

| Channels | Device | Package | Nominal Current | Max $R_{DS(on)}$ @ 150°C | Features |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **CH1 – CH6** | Infineon `BTS7004-1EPP` (×6) | PG-TSDSO-14 | **15 A** / ch | 8.0 mΩ | Integrated current sense (`IS`), open-load ON/OFF, over-temp & short latch |
| **CH7 – CH8** | Infineon `BTS50015-1TAD` (×2) | PG-TO-263-7-8 (D²PAK-7) | **25–30 A** / ch (33 A nom) | ~3.0 mΩ (1.5 mΩ typ) | Heavy loads (light bars, air compressors), `ReverSave`, `IS` sense (`BTS50025-1TAD` drop-in alt) |

### 3.2 Control & Current Sensing
- **Direct PWM Control:** All 8 `IN` pins connect directly to dedicated ESP32-S3 GPIOs (`GPIO13–18`, `GPIO21`, `GPIO38`) through `1kΩ` series protection resistors.
- **Ganged Diagnosis Enable (`DEN`):** `U6–U11` (`CH1–CH6`) and `U21` (12V RGBW) `DEN` pins tie together to `PROFET_DEN` (`U18 QF` via `1.2kΩ` `R125` + `10kΩ` PD to `GND`).
- **Dedicated Sense Resistors + MUX + Clamps:** Each PROFET `IS` pin terminates into its own `1.2kΩ (1%)` resistor to `GND`, filtered by `1kΩ` + `10nF` RC and clamped to `+3V3`/`GND` via `BAV99` (`C2500` Basic) before `U16` (`CD74HC4051M96`) → `GPIO2 (ADC1_CH1)`. (`U21` RGBW `IS` routes directly to `GPIO3 / RGBW_IS`.)
- **Hardware-Truth Output ON LEDs:** Every channel has a **Green LED** (`LED43–50`) wired from physical PROFET `OUT` through `10kΩ` + `1N4148WS` reverse clamp to `GND`.

---

## 4. RGB Lighting Stage

### 4.1 2× Addressable Digital LED Channels (`J13`, 6-pos `3.81 mm`)
- **Pins:** `GPIO47` (`ADDR_LED1_DATA`) and `GPIO43` (`ADDR_LED2_DATA`), each with `10kΩ` pull-down.
- **Level Shifting & Protection:** `2× SN74AHCT1G125DBVR` (`U19`, `U20`) powered from switched `V_5V_AUX` (`/OE` via `Q5` `AO3400A`), `330Ω` damping, shared `USBLC6-2SC6` (`D12`) ESD array, and shared `1.1A` PTC (`F2`). Consolidated onto **`J13`** (`5V1 / D1 / G1 / 5V2 / D2 / G2`).

### 4.2 1× Analog 12V RGBW Zone (`J15`, 5-pos `5.08 mm`)
- **Solid-State eFuse (`U21` `BTS7004-1EPP`):** Replaces the bulky THT blade fuse with a 7th JLCPCB-placed `BTS7004-1EPP` enabled by `U18 QH` (`RGBW_EN`), providing programmable over-current limit & `GPIO3` (`RGBW_IS`) current telemetry!
- **Low-Side PWM Drivers (`Q1–Q4`, `4× AO3400A`):** Driven directly by 3.3V ESP32-S3 LEDC PWM (`GPIO39–42`) with `100Ω` gate resistors and `10kΩ` pull-downs → `J15` (`12V / R- / G- / B- / W-`).

---

## 5. 8-Channel Universal Tri-State Inputs & Alpine KAC-001

### 5.1 Alpine KAC-001 Compatibility Reference

| SwitchBot Input | Alpine KAC-001 Pin | Wire Color | Function |
| :--- | :--- | :--- | :--- |
| `IN1` | Pin 17 | Purple | Output 1 (`-` 250 mA) |
| `IN2` | Pin 5 | White / Red | Output 2 (`-` 250 mA) |
| `IN3` | Pin 18 | Brown | Output 3 (`-` 250 mA) |
| `IN4` | Pin 6 | Blue | Output 4 (`-` 250 mA) |
| `IN5` | Pin 19 | Green | Output 5 (`-` 250 mA) |
| `IN6` | Pin 7 | Pink | Output 6 (`-` 250 mA) |
| `IN7` | Pin 20 | White | Output 7 (`-` 250 mA) |
| `IN8` | Pin 8 | Gray | Output 8 (`-` 250 mA) |

### 5.2 Universal Biased Divider Topology (Per Channel)
Each input passes through a `SMAJ24CA` TVS to `GND`, a `33kΩ` series resistor into a `22kΩ / 22kΩ` mid-rail bias (`+3V3` / `GND`), `BAV99` clamp, and `10nF` cap into `U15` (`CD74HC4051M96`) → `GPIO1 (ADC1_CH0)`:
- **GND Active (KAC-001 / GND switch):** ~1.24 V (`< 1.45 V`)
- **Open / Floating:** ~1.65 V (`1.45 V – 2.05 V`)
- **+5V Active:** ~2.49 V (`2.05 V – 2.85 V`)
- **+12V Active:** ~3.30 V clamped (`> 2.85 V`)

---

## 6. Jeep Wrangler JK CAN-IHS Interface

- **Transceiver:** TI `TCAN1044VDRQ1` (SOIC-8), `VCC = V_5V_SYS`, `VIO = +3V3`. `STB` wired to `U18 QE` (`CAN_STB`, `10kΩ` PU to `+3V3`) for safe standby during boot/sleep.
- **Protection & Termination:** `PESD2CAN` bidirectional ESD + `ACT45B-510` choke + switchable `62Ω + 62Ω` termination across `JP1` (**OPEN** by default). Any Classic CAN 2.0 bitrate (`25 kbps – 1 Mbps`; `125 kbps` JK CAN-IHS default, Listen-Only at boot).

---

## 7. Diagnostics & Visual Indicators (21 LEDs)

Through the clear-lid `Hammond 1554H2GYCL` enclosure:
- **8× Green Output ON LEDs:** Hardware-truth directly off PROFET `OUT` pins
- **8× Red Output Fault LEDs:** Driven by `U17` (`74HC595D`)
- **5× System Status LEDs:** `+3V3` `PWR` (Green), `CAN` (Green, `U18 QA`), `BLE` (Amber/Yellow, `U18 QB`), `FLT` (Red, `U18 QC`), `HB` (Green, `U18 QD`)

---

## 8. Complete ESP32-S3-WROOM-1-N8 / N16R8 Pinout & Shift Register Map

> **Strict Pin Rules Enforced:** Zero ADC2 usage (`GPIO11–20` digital-only); `GPIO26–32` (Flash) & `GPIO35–37` (Octal PSRAM) untouched; strapping `GPIO45/46` unconnected.

### 8.1 ESP32-S3-WROOM-1 GPIO Table

| GPIO | Module Pin | Peripheral / Domain | Signal Name | Direction / Notes |
| :--- | :--- | :--- | :--- | :--- |
| `GPIO0` | Pin 27 | Strapping / BOOT | `BOOT_N` | Input w/ `10kΩ` PU + tactile `SW1` (`TS-1187A`) |
| `GPIO1` | Pin 39 | `ADC1_CH0` | `MUX1_COM` | Analog in: 8× Universal Inputs (`U15`) |
| `GPIO2` | Pin 38 | `ADC1_CH1` | `MUX2_COM` | Analog in: 8× PROFET `IS` sense (`U16`) |
| `GPIO3` | Pin 15 | `ADC1_CH2` | `RGBW_IS` | Analog in: `U21` 12V RGBW eFuse `IS` sense |
| `GPIO4` | Pin 4 | `ADC1_CH3` | `VBATT_SENSE` | Analog in: `47kΩ / 10kΩ` battery sense + `BAV99` |
| `GPIO5` | Pin 5 | `ADC1_CH4` | `TEMP_SENSE` | Analog in: `10kΩ` NTC divider near CH7/CH8 |
| `GPIO6` | Pin 6 | RTC Wake / Input | `IGN_SENSE` | Input: Ignition/ACC active-HIGH (`47k/15k` + `BAV99`) |
| `GPIO7` | Pin 7 | RTC Wake / Input | `INPUT_WAKE_N` | Input: `MCP6541` active-LOW GND-switch wake |
| `GPIO8` | Pin 12 | Digital Out | `SR_LATCH` | Shift register latch (`RCLK`, `10kΩ` PD) |
| `GPIO9` | Pin 17 | TWAI RX / RTC Wake | `CAN_RX` | Input from `TCAN1044 RXD` + deep-sleep WUP wake |
| `GPIO10` | Pin 18 | Digital Out | `MUX_S0` / `SR_DATA` | Shared MUX A0 & `U18` shift register `SER` data |
| `GPIO11` | Pin 19 | Digital Out | `MUX_S1` / `SR_CLK` | Shared MUX A1 & `U17/U18` shift register `SRCLK` |
| `GPIO12` | Pin 20 | Digital Out | `MUX_S2` | Shared MUX A2 |
| `GPIO13–18` | Pins 21–23, 8–10 | Digital / LEDC PWM | `OUT1_IN` – `OUT6_IN` | PROFET CH1–CH6 `BTS7004-1EPP` (15A) |
| `GPIO19–20` | Pins 13–14 | Native USB | `USB_DM` / `USB_DP` | Native USB-C (`USBLC6-2SC6`) |
| `GPIO21` | Pin 11 | Digital / LEDC PWM | `OUT7_IN` | Power PROFET CH7 `BTS50015-1TAD` (30A) |
| `GPIO26–32` | — | *Reserved* | — | Internal SPI Flash (DO NOT CONNECT) |
| `GPIO35–37` | Pins 28–30 | *Reserved* | — | Internal Octal PSRAM (DO NOT CONNECT) |
| `GPIO38` | Pin 31 | Digital / LEDC PWM | `OUT8_IN` | Power PROFET CH8 `BTS50015-1TAD` (30A) |
| `GPIO39–42` | Pins 32–35 | LEDC PWM | `RGBW_R/G/B/W_PWM` | 4× `AO3400A` low-side PWM gates (`100Ω + 10kΩ` PD) |
| `GPIO43` | Pin 37 | RMT Ch1 | `ADDR_LED2_DATA` | Addressable RGB Ch2 (`10kΩ` PD → `SN74AHCT1G125`) |
| `GPIO44` | Pin 36 | Digital Out | `SR_OE_N` | Shift register `/OE` (`10kΩ` PU → blanks LEDs during boot/sleep) |
| `GPIO45–46` | Pins 26, 16 | *Strapping* | — | Unconnected |
| `GPIO47` | Pin 24 | RMT Ch0 | `ADDR_LED1_DATA` | Addressable RGB Ch1 (`10kΩ` PD → `SN74AHCT1G125`) |
| `GPIO48` | Pin 25 | TWAI TX | `CAN_TX` | Output to `TCAN1044 TXD` (`10kΩ` PU) |

### 8.2 2× `74HC595D,118` Shift Register Chain (`16/16` Outputs Used)

| IC | Bit | Net / Function | Active State / Pull |
| :--- | :--- | :--- | :--- |
| **`U18`** (First) | `QA–QD` | `SYS_CAN_GRN`, `SYS_BLE_BLU`, `SYS_FLT_RED`, `SYS_HB_GRN` | Active-LOW (`1kΩ` series to `+3V3`) |
| **`U18`** | `QE` | `CAN_STB` | HIGH = Standby (`10kΩ` PU to `+3V3`) |
| **`U18`** | `QF` | `PROFET_DEN` (via `1.2kΩ` `R125`) | HIGH = Diagnosis On (`10kΩ` PD to `GND`) |
| **`U18`** | `QG` | `LED_5V_EN` (`Q6/Q7` + `Q5`) | HIGH = `V_5V_AUX` On (`10kΩ` PD to `GND`) |
| **`U18`** | `QH` | `RGBW_EN` (`U21 IN`) | HIGH = `12V RGBW` On (`10kΩ` PD to `GND`) |
| **`U17`** (Chained) | `QA–QH` | `FLT_1_RED` – `FLT_8_RED` | Active-LOW (`1kΩ` series to `+3V3`) |

---

## 9. Mechanical, PCB Stackup & Enclosure

- **PCB:** **`100.0 × 100.0 mm`** 4-layer FR-4 (`JLC04161H-7628`, **`1 oz` outer / `0.5 oz` inner copper**), exposed `B.Mask` openings on high-current `+12V`, `CH1–CH8`, and `RGBW` trunks.
- **RF Antenna:** `ESP32-S3-WROOM-1` right-edge antenna keepout wing (`x ≥ 91.72 mm, y = 32.48..80.53 mm`).
- **Enclosure:** Compact **`Hammond 1554H2GYCL`** (`180 × 120 × 60 mm` clear polycarbonate lid, IP67) mounting directly to molded plastic PCB standoffs (eliminates galvanized steel panel & short risk under M6 studs).
