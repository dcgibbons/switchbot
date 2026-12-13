# SwitchBot v1.0 — Locked Rev A Engineering Specification

**Target Vehicle:** Jeep Wrangler JK (2007–2018, primary CAN-IHS profile validated on 2011–2018 JK) and general 12V automotive systems  
**Mounting:** Engine-bay IP67 clear-lid polycarbonate enclosure  
**Manufacturing:** KiCad 9, 4-layer FR-4 (`JLC04161H-7628`, `1 oz` outer / `0.5 oz` inner copper with `B.Mask` bus-bar openings), JLCPCB Economic PCBA (`298` SMT + `21` hand/THT)  
**Firmware Stack:** ESP-IDF (C/C++) on `ESP32-S3-WROOM-1-N16R8` (16MB Flash, 8MB Octal PSRAM)

---

## 1. System Overview & Architecture

SwitchBot v1.0 is an 8-channel solid-state Smart Automotive Power Distribution Module (PDM) combining:
- **8 high-side solid-state outputs** (6× 15A + 2× 25–30A) with per-channel current telemetry and resettable eFuse protection
- **8 universal tri-state inputs** (supporting Alpine KAC-001 open-drain GND triggers, +5V logic, and +12V switches) + dedicated Ignition/ACC wake
- **Jeep Wrangler JK CAN-IHS (125 kbps)** bus integration with deep-sleep Wake-Up Pattern (WUP)
- **2× addressable RGB data outputs** + **1× 4-channel 12V analog RGBW zone**
- **BLE 5 + Wi-Fi AP web fallback** with dual-partition OTA rollback and native USB-C flashing/diagnostics

```mermaid
flowchart LR
    BATT["12V Battery (M6 Studs, 100A Ext Fuse)"] --> PROT["Load Dump TVS (SMDJ24CA) + Logic Fuse/SS36"]
    PROT --> PWR["Power Rails: 3V3_SYS (LMR36520) / 5V_CAN (TPS7B8150) / 5V_AUX (LMR36520)"]
    PROT --> PROF["8x Infineon PROFETs: 6x BTS7004 (15A) + 2x BTS50015 (30A)"]
    PROF --> OUT["8x Heavy Screw Terminals + Green HW-Truth LEDs"]
    PROF -->|"IS Sense + RC"| MUX2["CD74HC4051 #2 (Current ADC)"]
    MUX2 -->|"GPIO2 (ADC1)"| MCU["ESP32-S3-WROOM-1-N16R8"]
    IN["8x Universal Inputs (KAC-001 / +5V / +12V) + IGN"] -->|"Biased Divider + BAT54S"| MUX1["CD74HC4051 #1 (Input ADC)"]
    IN -->|"Diode-OR Wake"| MCU
    MUX1 -->|"GPIO1 (ADC1)"| MCU
    MCU <-->|"TWAI 125kbps"| CAN["TCAN1044VDRQ1 + PESD2CAN"]
    CAN <--> JK["Jeep JK CAN-IHS Bus"]
    MCU <-->|"USB-C + USBLC6"| USB["USB-C Bench Flash / Serial"]
    MCU <-->|"I2C (GPIO8/9)"| EXP["2x TCA9555PWR (0x20, 0x21)"]
    EXP --> LEDS["Fault / Input / System LEDs + Control Enables"]
    MCU -->|"RMT -> SN74AHCT1G125"| ARGB["2x Addressable RGB (5V Data)"]
    MCU -->|"LEDC PWM -> 4x AO4406A"| RGBW["1x 12V Analog RGBW Zone"]
    MCU <-->|"BLE 5 / Wi-Fi AP"| APP["Mobile App & Web UI"]
```

---

## 2. Power Supply & Deep-Sleep Architecture

### 2.1 Main Power Bus (80–100A) & Reverse Polarity
- **Terminals:** M6 (`+12V_BATT`) and M6 (`GND`) brass/stainless studs on high-copper bus pours. Requires an **external 100A ANL/MIDI fuse** within 18 inches of the vehicle battery positive post.
- **Load Dump Protection:** Heavy-duty bidirectional TVS (`SMDJ24CA` / `5.0SMDJ24A`) placed directly across the M6 `+12V_BATT` and `GND` bus bars.
- **High-Current Reverse Polarity:** Rather than inserting a lossy 100A series MOSFET, all 8 Infineon PROFETs feature integrated `ReverSave™` reverse-battery protection paired with a shared logic/ground protection network (`150Ω` `R50` resistor + `SS36C` `D38` Schottky diode to `GND` on PROFET ground pins per Infineon datasheet).

### 2.2 Logic Input Protection
- **Logic Rail Switching & ESD:** Logic rails tap `+12V_BATT` through a **1.1A resettable PTC fuse (`F1`, `1812L110`)**, a **60V/3A Schottky reverse-polarity diode (`D31`, `SS36C`)**, and a **`SMBJ24CA` (`D2`) TVS** + bulk/ceramic decoupling (`100µF/50V` electrolytic `C1` + `10µF/50V` X7R `C2/C4`).

### 2.3 Regulated Rails

| Rail | Regulator | Input | Output | Quiescent Current | Domain / Role |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`3V3_SYS`** | TI `LMR36520ADDAR` (65V, 2A Buck) | Protected 12V | 3.3V @ 2A | ~25 µA (PFM) | Always-on: `ESP32-S3`, `TCA9555` ×2, `CD74HC4051` ×2, `TCAN1044` `VIO` |
| **`3V3_USB`** | `AP2112K-3.3` (OR-ed w/ Schottky) | USB-C VBUS 5V | 3.3V @ 600mA | — | Bench flashing & diagnostics over USB-C without 12V connected |
| **`5V_CAN`** | TI `TPS7B8150-Q1` (40V, 150mA LDO) | Protected 12V | 5.0V @ 150mA | ~3 µA | Always-on: `TCAN1044VDRQ1` `VCC` (keeps CAN WUP receiver alive in sleep) |
| **`5V_AUX`** | TI `LMR36520ADDAR` (65V, 2A Buck) | Protected 12V | 5.0V @ 2A | Shutdown (~1 µA) | Switched via `LED_5V_EN`: `SN74AHCT1G125` buffers + 1A PTC-fused 5V LED supply |

> **USB-C Bench Isolation:** Both `3V3_SYS` and `3V3_USB` combine through a **`LM66200DRLR` (`U26`) dual ideal-diode power mux** so USB-C back-powering never energizes the vehicle 12V rails, and 12V never back-feeds the USB host.

### 2.4 Smart Sleep, Camp Mode & Low-Voltage Cutoff (LVC)
- **Active Mode:** Awake whenever `IGN_SENSE` (`GPIO6`) is HIGH, or CAN bus activity is present, or outputs are commanded ON.
- **Camp Mode:** Configurable post-key-off timer (default 30 min, configurable 0 min to 12 hours in NVS) keeps BLE advertising and outputs available when parked at camp.
- **Deep Sleep (< 0.25 mA target total board draw):**
  - Firmware disables `PROFET_DEN`, disables `LED_5V_EN` (`5V_AUX` off), sets `CAN_STB` HIGH (`TCAN1044` in ultra-low-power Standby with Wake-Up Pattern detection enabled), and enters ESP32-S3 Deep Sleep.
  - **RTC Wake Sources:**
    1. `GPIO6` (`IGN_SENSE`) — active-HIGH on Ignition/ACC
    2. `GPIO3` (`CAN_RX`) — active-LOW pulse from `TCAN1044` Wake-Up Pattern (WUP)
    3. `GPIO7` (`INPUT_WAKE_N`) — active-LOW diode-OR pulse from any GND/KAC-001 switch press
- **Low-Voltage Cutoff (LVC):** Monitors `VBATT_SENSE` (`GPIO4`). If battery drops below configurable threshold (default **11.8 V** continuous for **60 s**), sheds non-critical outputs (with configurable per-channel "essential" bypass), logs an LVC fault, and enters deep sleep until Ignition returns or battery recovers above 12.6 V.

---

## 3. 8-Channel Solid-State Output Stage

### 3.1 Channel Allocation

| Channels | Device | Package | Nominal Current | Max $R_{DS(on)}$ @ 150°C | Features |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **CH1 – CH6** | Infineon `BTS7004-1EPP` (×6) | PG-TSDSO-14 | **15 A** / ch | 8.0 mΩ | Integrated current sense (`IS`), open-load ON/OFF, over-temp & short latch |
| **CH7 – CH8** | Infineon `BTS50015-1TAD` (×2) | PG-TO-263-7-8 (D²PAK-7) | **25–30 A** / ch (33 A nom) | ~3.0 mΩ (1.5 mΩ typ) | Heavy loads (light bars, air compressors), `ReverSave`, `IS` sense |

### 3.2 Control & Current Sensing
- **Direct PWM Control:** All 8 `IN` pins connect directly to dedicated ESP32-S3 GPIOs (`GPIO13–18`, `GPIO21`, `GPIO38`) through `1kΩ` series protection resistors, enabling independent hardware LEDC PWM dimming, strobe patterns, and capacitive inrush soft-start.
- **Ganged Diagnosis Enable (`DEN`):** All 6 `BTS7004-1EPP` (`CH1–CH6`) `DEN` pins are tied together to `PROFET_DEN` (`EXP2 P0.1`) with a `10kΩ` pull-down to `GND` so diagnosis stays disabled during MCU reset/deep sleep. The 2× `BTS50015-1TAD` (`CH7–CH8`, 7-pin TO-263-7) have no `DEN` pin and output proportional `IS` current sense automatically whenever `IN` is active.
- **Dedicated Sense Resistors + MUX:** Each PROFET `IS` pin terminates into its own `1.2kΩ (1%)` resistor to `GND` (keeping each sense output independent even when ganged `DEN` is active), filtered by `1kΩ` + `10nF` RC and clamped to `3.3V` via `BAT54S` before entering `MUX2` (`CD74HC4051M96`, `U_MUX2`) -> `GPIO2 (ADC1_CH1)`.
- **Hardware-Truth Output ON LEDs:** Every channel has a dedicated **Green LED** wired directly from its physical PROFET `OUT` pin through a `10kΩ` (0805) current-limiting resistor to `GND` — verifying physical 12V presence at the output screw terminal independent of firmware state.

---

## 4. RGB Lighting Stage

### 4.1 2× Addressable Digital LED Channels (RMT)
- **Pins:** `GPIO47` (`ADDR_LED1_DATA`) and `GPIO44` (`ADDR_LED2_DATA`, `10kΩ` pull-down to `GND` to prevent boot glitches).
- **Level Shifting & Protection:** Each channel drives a TI `SN74AHCT1G125DBVR` (`U19`, `U20`) 5V CMOS buffer powered from `5V_AUX`, with `/OE` gated by inverted `LED_5V_EN` (`Q5`, `AO3400A` inverter + `10kΩ` pull-up so outputs are high-Z when `5V_AUX` is off), followed by a `330Ω` series damping resistor and `SMF6.0A` (`D12`, `D13`) TVS/ESD diode.
- **Terminals:** 2× 3-pin screw terminal blocks (`+5V_AUX` via shared 1A PTC fuse, `DATA`, `GND`).
  - For **12V WS2815 whips/strips**: connect strip `+12V` to any SwitchBot 12V PROFET output, `DATA` to `DATA`, and `GND` to `GND`.
  - For **5V WS2812B/SK6812 strips**: power directly from the terminal's PTC-fused `+5V_AUX` (up to 1A) or an external 5V buck.

### 4.2 1× Analog 12V RGBW Zone (Rock Lights / Underbody)
- **Topology:** Common-anode `+12V` feed protected by a dedicated **10A MINI blade fuse (`F3`, Keystone `3568`)** + 4× low-side N-channel logic-level MOSFETs (`Q1–Q4`, `AO4406A`, SO-8, `30V / 13A`) buffered by 4× `SN74AHCT1G125DBVR` (`U21–U24`) 5V gate drivers from ESP32-S3 LEDC PWM (`GPIO39–GPIO42`) with `100Ω` gate resistors, `10kΩ` gate pull-downs, and `SS36C` (`D32–D35`) flyback diodes on each channel.
- **Terminals:** 5-pin screw terminal block (`+12V_RGBW`, `R-`, `G-`, `B-`, `W-`), rated up to 5A per color channel (10A total zone).

---

## 5. 8-Channel Universal Tri-State Inputs & Alpine KAC-001

### 5.1 Alpine KAC-001 Compatibility Reference
The Alpine `KAC-001` provides 8 low-current open-drain **GND (`-`) triggers (250 mA max)**:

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
Each of the 8 inputs passes through a `SMAJ24CA` TVS diode to `GND`, then a `33kΩ` series resistor into a mid-rail bias node formed by `22kΩ` to `3V3_SYS` and `22kΩ` to `GND`, clamped via `BAT54S` to `3V3_SYS`/`GND` and filtered with `10nF` before feeding `MUX1` (`CD74HC4051M96`, `U_MUX1`) -> `GPIO1 (ADC1_CH0)`.

| External Input State | Calculated Node Voltage | ADC Classification Window |
| :--- | :--- | :--- |
| **GND Active** (KAC-001 / Ground switch) | ~1.24 V | `< 1.45 V` |
| **Open / Floating** | ~1.65 V | `1.45 V – 2.05 V` |
| **+5V Active** (+5V logic trigger) | ~2.49 V | `2.05 V – 2.85 V` |
| **+12V Active** (+12V–14.4V switch) | ~3.30 V (clamped) | `> 2.85 V` |

### 5.3 Deep-Sleep Switch Wakeup & Ignition Sense
- **GND-Switch Wakeup (`GPIO7 / INPUT_WAKE_N`):** Cathodes of 8× dual-diode arrays (`BAT54A`, `D27–D30`) connect to `IN1–IN8` (at the terminal side of the `33kΩ` resistor); common anodes pull up to `3V3_SYS`, divide 1:2 into the positive input of an `LM393` comparator (`U25`) against a `0.77V` reference, and drive `GPIO7` active-LOW whenever any KAC-001 or GND switch pulls below threshold.
- **Ignition / ACC Wakeup (`GPIO6 / IGN_SENSE`):** Dedicated terminal with `SMAJ24CA` TVS, `47kΩ / 15kΩ` voltage divider (14.4V -> ~3.48V clamped via `BAT54S` to `3V3_SYS`, 12V -> ~2.90V, 6V -> ~1.45V), and `100nF` debounce cap feeding `GPIO6` (active-HIGH RTC wake).

---

## 6. Jeep Wrangler JK CAN-IHS Interface

- **Transceiver:** TI `TCAN1044VDRQ1` (SOIC-8), `VCC = 5V_CAN` (always on for WUP), `VIO = 3V3_SYS`.
- **Standby Safety:** `STB` pin wired to `EXP2 P0.0` with a `10kΩ` pull-up to `3V3_SYS` so the transceiver boots in Standby and never disturbs the vehicle bus during MCU reset or deep sleep.
- **Bus Protection:** `PESD2CAN` dual bidirectional CAN ESD diode + `ACT45B-510` common-mode choke.
- **Termination & Bitrate:** Symmetric switchable termination (`62Ω + 62Ω`, `R110`/`R111`, `124Ω` total) across a 2-pin jumper header (`JP1`), **OPEN by default** when tapping the already-terminated Jeep JK CAN-IHS bus. Supports any Classic CAN 2.0 bitrate from `25 kbps` to `1 Mbps` in firmware (default `125 kbps` JK CAN-IHS; also compatible with `500 kbps` JK CAN-C).
- **Target Bus & Known JK Signals (125 kbps Classic CAN, 2011–2018 JK):**
  - `0x208` — Exterior lighting (`data[0] & 0x20` = High Beams active)
  - `0x20B` — Power/ignition status (`data[0]` ACC/RUN state)
  - `0x295` — Optional EVIC SAT radio text display (disabled by default; firmware boots in **Listen-Only / Silent** TWAI mode unless EVIC TX is explicitly enabled by user)
  - Additional JK signals (reverse, fog lights, door ajar) configurable via user CAN frame matcher / DBC map stored in NVS.

---

## 7. Diagnostics & Visual Indicators

Through the **clear-lid IP67 polycarbonate enclosure**, all board LEDs are visible at a glance:
- **8× Green Output ON LEDs:** Hardware-truth directly off PROFET `OUT` pins
- **8× Red Output Fault LEDs:** Driven by `U_EXP1 P0.0–P0.7` (solid = over-current/short latch, fast blink = open-load, slow blink = thermal warning)
- **8× Amber Input Activity LEDs:** Driven by `U_EXP1 P1.0–P1.7` (lit when corresponding `IN1–IN8` is active GND/+5V/+12V)
- **System LEDs:** `3V3_SYS` Power (hardware LED), CAN Activity (`EXP2 P0.3`), BLE Connected (`EXP2 P0.4`), System Fault/LVC (`EXP2 P0.5`), Firmware Heartbeat (`EXP2 P0.6`)
- **Telemetry & Fault Log:** Live per-channel current (mA), `VBATT` (`GPIO4`), power-stage NTC temp (`GPIO5`), ESP32 die temp, CAN bus frame counters/RX rate, and persistent ring-buffer fault log in NVS.

---

## 8. Complete ESP32-S3-WROOM-1-N16R8 Pinout & I2C Expander Map

> **Strict Pin Rules Enforced:**  
> 1. **Zero ADC2 usage** (`GPIO11–20` are digital-only so Wi-Fi/BLE never collide with ADC reads).  
> 2. **Reserved Flash (`GPIO26–32`) & Octal PSRAM (`GPIO35–37`)** are completely untouched.  
> 3. **Strapping Pins (`GPIO0, 3, 45, 46`):** `GPIO45` and `GPIO46` are left unconnected; `GPIO0` is BOOT button only; `GPIO43` (`UART0_TX`) is an unused debug test pad (`CAN_TX` is on `GPIO48`).

### 8.1 ESP32-S3-WROOM-1-N16R8 GPIO Table

| GPIO | Peripheral / Domain | Signal Name | Direction / Notes |
| :--- | :--- | :--- | :--- |
| `GPIO0` | Strapping / BOOT | `BOOT_N` | Input w/ `10kΩ` PU + tactile switch |
| `GPIO1` | `ADC1_CH0` | `MUX1_COM` | Analog in: 8× Universal Inputs (`CD74HC4051 #1`) |
| `GPIO2` | `ADC1_CH1` | `MUX2_COM` | Analog in: 8× PROFET `IS` sense (`CD74HC4051 #2`) |
| `GPIO3` | TWAI RX / RTC Wake | `CAN_RX` | Input from `TCAN1044 RXD` + deep-sleep WUP wake |
| `GPIO4` | `ADC1_CH3` | `VBATT_SENSE` | Analog in: `47kΩ / 10kΩ` divider from protected 12V |
| `GPIO5` | `ADC1_CH4` | `TEMP_SENSE` | Analog in: `10kΩ` NTC divider near CH7/CH8 |
| `GPIO6` | RTC Wake / Input | `IGN_SENSE` | Input: Ignition/ACC active-HIGH wake |
| `GPIO7` | RTC Wake / Input | `INPUT_WAKE_N` | Input: Diode-OR active-LOW GND-switch wake |
| `GPIO8` | I2C0 SDA | `I2C_SDA` | Bidir w/ `4.7kΩ` PU (`TCA9555` `0x20`, `0x21`) |
| `GPIO9` | I2C0 SCL | `I2C_SCL` | Output w/ `4.7kΩ` PU |
| `GPIO10` | Digital Out | `MUX_S0` | Shared MUX address bit 0 (`MUX1` & `MUX2`) |
| `GPIO11` | Digital Out | `MUX_S1` | Shared MUX address bit 1 (`MUX1` & `MUX2`) |
| `GPIO12` | Digital Out | `MUX_S2` | Shared MUX address bit 2 (`MUX1` & `MUX2`) |
| `GPIO13` | Digital / LEDC PWM | `OUT1_IN` | PROFET CH1 `BTS7004-1EPP` (15A) |
| `GPIO14` | Digital / LEDC PWM | `OUT2_IN` | PROFET CH2 `BTS7004-1EPP` (15A) |
| `GPIO15` | Digital / LEDC PWM | `OUT3_IN` | PROFET CH3 `BTS7004-1EPP` (15A) |
| `GPIO16` | Digital / LEDC PWM | `OUT4_IN` | PROFET CH4 `BTS7004-1EPP` (15A) |
| `GPIO17` | Digital / LEDC PWM | `OUT5_IN` | PROFET CH5 `BTS7004-1EPP` (15A) |
| `GPIO18` | Digital / LEDC PWM | `OUT6_IN` | PROFET CH6 `BTS7004-1EPP` (15A) |
| `GPIO19` | USB-OTG / JTAG | `USB_DM` | Native USB D- (`USBLC6-2SC6` ESD) |
| `GPIO20` | USB-OTG / JTAG | `USB_DP` | Native USB D+ (`USBLC6-2SC6` ESD) |
| `GPIO21` | Digital / LEDC PWM | `OUT7_IN` | Power PROFET CH7 `BTS50015-1TAD` (30A) |
| `GPIO26–32` | *Reserved* | — | Internal SPI Flash (DO NOT CONNECT) |
| `GPIO35–37` | *Reserved* | — | Internal Octal PSRAM (DO NOT CONNECT) |
| `GPIO38` | Digital / LEDC PWM | `OUT8_IN` | Power PROFET CH8 `BTS50015-1TAD` (30A) |
| `GPIO39` | LEDC PWM | `RGBW_R_PWM` | Analog 12V RGBW Red FET gate |
| `GPIO40` | LEDC PWM | `RGBW_G_PWM` | Analog 12V RGBW Green FET gate |
| `GPIO41` | LEDC PWM | `RGBW_B_PWM` | Analog 12V RGBW Blue FET gate |
| `GPIO42` | LEDC PWM | `RGBW_W_PWM` | Analog 12V RGBW White FET gate |
| `GPIO43` | UART0 TX | `UART0_TX_TP` | Unused debug test pad only |
| `GPIO44` | RMT Ch1 | `ADDR_LED2_DATA` | Addressable RGB Ch2 (`10kΩ` PD -> `SN74AHCT1G125`) |
| `GPIO45` | *Strapping* | — | Unconnected (`VDD_SPI` = 3.3V) |
| `GPIO46` | *Strapping* | — | Unconnected (ROM boot log) |
| `GPIO47` | RMT Ch0 | `ADDR_LED1_DATA` | Addressable RGB Ch1 (`10kΩ` PD -> `SN74AHCT1G125`) |
| `GPIO48` | TWAI TX | `CAN_TX` | Output to `TCAN1044 TXD` |

### 8.2 I2C I/O Expanders (`TCA9555PWR`, 400 kHz)

| Expander | Addr | Port 0 (`P0.0–P0.7`) | Port 1 (`P1.0–P1.7`) |
| :--- | :--- | :--- | :--- |
| **`U_EXP1`** | `0x20` | `FAULT_LED_1..8` (Red Output Fault LEDs, active-LOW) | `IN_LED_1..8` (Amber Input Activity LEDs, active-LOW) |
| **`U_EXP2`** | `0x21` | `P0.0`: `CAN_STB` (`10kΩ` PU)<br>`P0.1`: `PROFET_DEN` (`10kΩ` PD, `BTS7004` CH1–CH6)<br>`P0.2`: `LED_5V_EN` (`10kΩ` PD)<br>`P0.3`: `SYS_LED_CAN`<br>`P0.4`: `SYS_LED_BLE`<br>`P0.5`: `SYS_LED_FAULT`<br>`P0.6`: `SYS_LED_HB`<br>`P0.7`: `SPARE_P07` | `P1.0–P1.7`: `SPARE_P10..P17` (Spare test pads / future expansion) |

---

## 9. Mechanical, PCB Stackup & Enclosure

- **PCB:** 4-layer FR-4, `150 × 100 mm`, **`1 oz` outer copper / `0.5 oz` inner copper** (`JLC04161H-7628`, JLCPCB Economic PCBA) with exposed `B.Mask` high-current bus-bar openings on `B.Cu` (for solder/wire reinforcement along the `+12V` and `CH7`/`CH8` trunks) and matte-black soldermask.
- **RF Antenna:** `ESP32-S3-WROOM-1-N16R8` PCB antenna placed in a full 4-layer non-copper keepout wing on the right board edge (`x ≥ 141.72 mm`) facing the polycarbonate clear lid (keep metal brackets away from that corner).
- **Hybrid Enclosure & Connectors:**
  - **Enclosure:** Off-the-shelf clear-lid IP67 polycarbonate box (e.g., Hammond `1554VA2GYCL` or Polycase `WC-42`) with EPDM gasket and stainless mounting feet.
  - **Cable Entry:** Waterproof PG/M nylon cable glands drilled in bottom/side walls — supports wiring accessories directly to internal terminals OR running external sealed Deutsch DT/DTP/DTM pigtails through the glands with **zero CNC rectangular cutouts**.
  - **High-Current Terminals:** M6 battery (`+`) & ground (`-`) studs + 8× 30A barrier/screw terminal blocks for `CH1–CH8`.
  - **Signal Terminals:** Pluggable/screw terminal blocks (3.81 mm / 5.08 mm) for `IN1–IN8 + IGN`, `CANH/CANL`, `RGBW`, and `ADDR_LED1/2`, plus internal `USB-C` receptacle for bench flashing.

---

## 10. Firmware (ESP-IDF) & Companion App Architecture

### 10.1 FreeRTOS Task Map
1. `io_scan_task` (100 Hz): Sweeps `MUX1` & `MUX2` via `GPIO10–12`, classifies 4-state inputs with debounce, converts `IS` voltages to mA, samples `VBATT` & NTC temp, updates `U_EXP1`/`U_EXP2` LEDs.
2. `rule_engine_task`: Evaluates NVS-persisted per-channel rules combining `(KAC-001 / hardwired IN1–IN8) + (BLE overrides) + (JK CAN signals)` into output actions (`ON/OFF`, `Momentary`, `PWM Dim %`, `Strobe`, `Auto-Off Timer`, `Master Override`).
3. `can_task`: ESP-IDF TWAI driver @ 125 kbps; listens to Jeep JK CAN-IHS frames (`0x208`, `0x20B`, user-configured IDs); Listen-Only by default unless EVIC TX enabled.
4. `rgb_task`: Hardware RMT driver for 2× addressable LED channels (predefined shows + custom effects) and LEDC PWM for 12V RGBW zone.
5. `ble_task`: NimBLE GATT server exposing live channel/input/VBATT/temp/fault characteristics, rule & RGB show configuration, and **BLE OTA** service.
6. `wifi_web_task`: On-demand Wi-Fi SoftAP (activated via BLE command or long-press BOOT) serving a lightweight embedded web dashboard + HTTP OTA upload fallback.
7. `power_mgmt_task`: Enforces Camp Mode countdown, LVC shedding, and clean deep-sleep transitions (`CAN_STB` high, `PROFET_DEN` low, `LED_5V_EN` low, RTC wake config).

### 10.2 OTA Safety
Dual OTA partition table (`ota_0` / `ota_1` + `otadata` + `nvs` + `coredump`) on 16MB Flash with `CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE=y` — new firmware must pass self-check and confirm valid app state within 30 s or bootloader automatically rolls back on next reset.
