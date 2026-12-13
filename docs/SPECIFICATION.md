# SwitchBot v1.0 — Locked Rev C Engineering Specification

**Target Vehicle:** Jeep Wrangler JK (2007–2018, primary CAN-IHS profile validated on 2011–2018 JK) and general 12V automotive systems  
**Mounting:** Split architecture — In-cab **custom 3D-printed ASA case** (~`16–18 mm` height, `117.0 × 63.0 mm` symmetric M3 standoff grid) wired to under-hood IP66 **`Bussmann 15303-2-2-4`** RTMR relay/fuse box  
**Manufacturing:** KiCad 9, 4-layer FR-4 (`126.0 × 72.0 mm`, `JLC04161H-7628`, `1 oz` outer / `0.5 oz` inner copper, Green soldermask), JLCPCB Economic PCBA (`219` SMT: `157` Basic + `62` Extended across `50` lines, plus `8` hand-solder/THT components)  
**Firmware Stack:** ESP-IDF (C/C++) on `ESP32-S3-WROOM-1-N8` (drop-in compatible w/ `N16R8`)

---

## 1. System Overview & Architecture

SwitchBot v1.0 Rev C eliminates engine-bay thermal/waterproofing failure modes and high-current PROFET board cost by relocating the electronics inside the passenger cabin and driving external IP66 `-40..125 °C` automotive relays in a **Bussmann `15303-2-2-4` RTMR**:
- **10× unified low-side outputs** (`CJ2310` `60V / 3A` + `SMAJ33A` `33V` unidirectional inductive-kick clamp to `GND` + Green hardware-truth ON LEDs) on right-angle locking Molex Micro-Fit 3.0 headers (`J3` `1×6` `OUT1–5 + G`, `J4` `1×6` `OUT6–10 + G`)
- **8× universal tri-state inputs** (Alpine `KAC-001` GND-active, Open, +5V, +12V) + dedicated Ignition/ACC wake (`J11` `1×10` Micro-Fit 3.0)
- **Jeep Wrangler JK CAN-IHS (`125 kbps`)** bus interface with symmetric split termination (`62Ω – JP1(2×2) – 62Ω` + `4.7 nF` `C49` cap, zero loading when open) and deep-sleep WUP on `RTC_GPIO3` (`J12` `1×3` Micro-Fit 3.0)
- **2× 5V addressable RGB data channels** (`J13` `1×4` Micro-Fit 3.0: `D1 / G / D2 / G`)
- **BLE 5 + Wi-Fi AP web UI** with OTA rollback and native SMD USB-C (`J16`)

```mermaid
flowchart LR
    PWR["In-Cab 12V Feed (J1 Micro-Fit 1x2)"] --> PROT["2A Fuse (F1) + SMDJ24CA + SS36C"]
    PROT --> BUCK5["U2 LMR36520 (5.17V V_5V_SYS)"]
    BUCK5 -->|"SS34 OR (w/ USB VBUS)"| BUCK3["U3 TLV62569DBVR (3.33V +3V3)"]
    BUCK3 -->|"Q11 AO3401A (BIAS_EN_N)"| BIAS["V_3V3_BIAS (Sleep Cutoff Rail)"]
    MCU["ESP32-S3-WROOM-1-N8"] -->|"GPIO10..14, 15..18, 21"| OUT["10x CJ2310 + SMAJ33A (J3, J4)"]
    OUT -->|"Relay Coils / PWM"| RTMR["Under-Hood Bussmann 15303-2-2-4 RTMR"]
    IN["8x Inputs + IGN (J11)"] -->|"SMAJ24CA + Divider + BAT54S"| MUX["U15 CD74HC4051M96"]
    MUX -->|"GPIO4"| MCU
    IN -->|"8x 1N4148WS + MCP6541"| MCU
    MCU <-->|"TWAI (CAN_TX/RX/STB)"| CAN["TCAN1044VDRQ1 + ACT45B + PESD2CAN"]
    CAN <--> JK["Jeep JK CAN-IHS (J12)"]
    MCU -->|"Q12 5V RGB_OE_N + SN74AHCT1G125"| ARGB["2x 5V RGB Data (J13)"]
```

---

## 2. Power Supply & Deep-Sleep Architecture

- **Input Protection (`J1` 1×2 Micro-Fit 3.0 `43650-0200`):** `2A / 63V` fast-acting `1206` SMD fuse (`F1`, `0466002.NRHF`) → `SMDJ24CA` (`D1`) load-dump TVS → `SS36C` (`D31`) reverse-polarity Schottky → bulk decoupling (`100µF/50V` `C1`, `2× 10µF/50V` `C2/C4`, `2× 100nF` `C3/C5`).
- **Always-On 5V (`U2` `LMR36520ADDAR`):** `5.17V` (`100k / 24k`), feeding `TCAN1044` `VCC`, `SN74AHCT1G125` `U19/U20` `VCC`, and `D36` `SS34`.
- **Dual `SS34` OR-ing (`D36/D37`) & 3.3V Sync Buck (`U3` `TLV62569DBVR`):** ORs `V_5V_SYS` and `USB_VBUS` into `V_5V_OR`, stepping down (`Vref = 0.60V`, `100k / 22k`) to **`3.327V`** `+3V3` (`L2 = SWPA4018S2R2MT`). Bench USB-C powers logic cleanly without back-feeding 12V.
- **Sleep-Cutoff Bias Rail (`V_3V3_BIAS`, `Q11` `AO3401A`):** Gate driven by `BIAS_EN_N` (`GPIO7`, `100k` pull-up to `+3V3` defaults OFF during reset/deep sleep). Disables static current through `LED29` (`PWR`), `LED31` (`CAN`), `LED32` (`HB`), `RT1` NTC divider, and `Q12` (`CJ2310` `RGB_OE_N` inverter driving `U19/U20 ~OE` cleanly to `5.17V` `V_5V_SYS` with `0 µA` `ΔIcc`) during deep sleep.
- **Battery & Thermal Telemetry:** `VBATT_SENSE` (`470kΩ / 100kΩ` + `BAT54S` `D16` → `GPIO1`), `TEMP_SENSE` (`10kΩ` NTC `RT1` + `10kΩ` on `V_3V3_BIAS` → `GPIO2`).
- **Micropower Wake (`U25` `MCP6541T-I/OT`, 600 nA):** `8× 1N4148WS` (`D64–D71`) diode-OR `IN1–IN8` into `WAKE_DIODE_OR` (`100kΩ` PU to `+3V3`) → `47kΩ` (`R102`) + `BAT54S` (`D73` → `V_ADC_CLAMP`/`GND`) compared against `1.348V` `WAKE_VREF` (`1MΩ / 680kΩ`), driving `GPIO6` (`INPUT_WAKE_N`) active-LOW.

---

## 3. 10-Channel Unified Low-Side Output Stage (`J3`, `J4`)

- **Topology (Ch 1–10):** `GPIO` → `100Ω` series gate resistor (`+ 100kΩ` PD to `GND` + `1kΩ` + Green `0805` ON LED) → `CJ2310` (`60V / 3A` SOT-23) → `OUT_DRAIN_{1..10}` clamped to `GND` by **`SMAJ33A`** (`33V` unidirectional TVS).
- **Zero Back-Feed Clamp:** Because `SMAJ33A` clamps inductive flyback spikes directly to `GND` at `33V` (well below `CJ2310` `60V` `Vds`), outputs driven from separate ignition/battery circuits never back-feed `+12V` into SwitchBot or keep relay coils half-energized.
- **Headers:** `J3` (`1×6` Micro-Fit 3.0 `43650-0600`: `OUT1–5 + G`), `J4` (`1×6` Micro-Fit 3.0 `43650-0600`: `OUT6–10 + G`).

---

## 4. Universal Inputs (`J11`), CAN-IHS (`J12`) & RGB (`J13`)

- **8× Universal Inputs (`J11` `1×10` Micro-Fit 3.0 `43650-1000`: `IN1–8, IGN, G`):** Each input has `SMAJ24CA` TVS → always-on `100kΩ` series → `100kΩ` (`+3V3`) / `100kΩ` (`GND`) divider (`GND = 1.11V`, `OPEN = 1.67V`, `+5V = 2.78V`, `+12V = ~3.17–3.33V` clamp; `~55 µA` total @ `12V` OPEN) + `BAT54S` clamp (`D56–D63`) to shared **`V_ADC_CLAMP`** bus (matched-die temperature-compensated Sziklai active clamp: diode-connected `Q15` `SS8550` + `10kΩ` `R103` / `100kΩ` `R104` reference driving `Q13` `SS8550` + `Q14` `SS8050` NPN shunt with `100kΩ` `R105/R106` and `100nF` `C47` + `10nF` `C48`; holds `3.06–3.10 V` across `-40..+85 °C`, `0 µA` `+3V3` back-feed, `≤ 3.50 V` at 9-pin `+38.9 V` load dump) + `10nF` cap → `U15` (`CD74HC4051M96`) → `GPIO4 (ADC1_CH3)`.
- **Ignition Input (`IGN_TERM`):** `SMAJ24CA` + `47kΩ / 15kΩ` divider + `BAT54S` (`D72` → `V_ADC_CLAMP`) + `100nF` → `GPIO5`.
- **CAN-IHS (`J12` `1×3` Micro-Fit 3.0 `43650-0300`: `H, L, G`):** `TCAN1044VDRQ1` (`U14`, `VCC = V_5V_SYS`, `VIO = +3V3`), `ACT45B-510` (`L3`), `PESD2CAN` (`D15`), symmetric split termination (`62Ω R107` – `JP1(1–2)` – `4.7 nF C49` – `JP1(3–4)` – `62Ω R108` to `GND`). Keep `JP1` **OPEN** when tapping an existing vehicle CAN bus (zero bus loading).
- **Addressable RGB Data (`J13` `1×4` Micro-Fit 3.0 `43650-0400`: `D1, G, D2, G`):** `Q12` (`CJ2310` `V_3V3_BIAS → 5.17V RGB_OE_N` inverter w/ `100kΩ` PD/PU) + `2× SN74AHCT1G125DBVR` (`U19/U20`, `VCC = V_5V_SYS`) + `330Ω` damping (`R111/R112`) + `USBLC6-2SC6` (`D12`).

---

## 5. Complete Rev C ESP32-S3-WROOM-1-N8 / N16R8 Pinout

> **Pin Rules Enforced:** Zero ADC2 usage (`GPIO11–20` digital-only); `GPIO26–32` (Flash) & `GPIO35–37` (Octal PSRAM) untouched; strapping `GPIO45/46` unconnected.

| GPIO | Module Pin | Peripheral / Domain | Signal Name | Direction / Notes |
| :--- | :--- | :--- | :--- | :--- |
| `GPIO0` | Pin 27 | Strapping / BOOT | `BOOT_N` | Input w/ `10kΩ` PU + tactile `SW1` |
| `GPIO1` | Pin 39 | `ADC1_CH0` | `VBATT_SENSE` | `470kΩ / 100kΩ` + `BAT54S` (`D16`) |
| `GPIO2` | Pin 38 | `ADC1_CH1` | `TEMP_SENSE` | `10kΩ` NTC (`RT1`) + `10kΩ` on `V_3V3_BIAS` |
| `GPIO3` | Pin 15 | TWAI RX / RTC Wake | `CAN_RX` | From `TCAN1044 RXD` + deep-sleep WUP wake (`RTC_GPIO3`) |
| `GPIO4` | Pin 4 | `ADC1_CH3` | `MUX1_COM` | Input MUX `U15` (`CD74HC4051M96`) output |
| `GPIO5` | Pin 5 | `ADC1_CH4` / RTC | `IGN_SENSE` | Ignition/ACC wake (`47kΩ / 15kΩ` + `BAT54S`) |
| `GPIO6` | Pin 6 | RTC Wake / Input | `INPUT_WAKE_N` | `MCP6541` active-LOW GND-switch wake |
| `GPIO7` | Pin 7 | Digital Out | `BIAS_EN_N` | Active-LOW sleep-cutoff (`Q11` + `Q12` `RGB_OE_N` shifter) |
| `GPIO8–9` | Pins 12, 17 | *Unconnected* | — | Reserved / unused |
| `GPIO10–14` | Pins 18–22 | Digital / LEDC PWM | `OUT1_CTRL` – `OUT5_CTRL` | `CJ2310` low-side outputs `CH1–5` (`J3`) |
| `GPIO15–18` | Pins 8–11 | Digital / LEDC PWM | `OUT6_CTRL` – `OUT9_CTRL` | `CJ2310` low-side outputs `CH6–9` (`J4`) |
| `GPIO19–20` | Pins 13–14 | Native USB | `USB_DM` / `USB_DP` | Native USB-C (`J16` + `USBLC6-2SC6`) |
| `GPIO21` | Pin 23 | Digital / LEDC PWM | `OUT10_CTRL` | `CJ2310` low-side output `CH10` (`J4`) |
| `GPIO26–32` | — | *Reserved* | — | Internal SPI Flash (DO NOT CONNECT) |
| `GPIO35–37` | Pins 28–30 | *Reserved* | — | Internal Octal PSRAM (DO NOT CONNECT) |
| `GPIO38–40` | Pins 31–33 | Digital Out | `MUX_S0` – `MUX_S2` | `U15` channel select (`100kΩ` PD) |
| `GPIO41` | Pin 34 | Digital Out | `CAN_STB` | `TCAN1044` Standby (`10kΩ` PU to `+3V3`) |
| `GPIO42` | Pin 35 | Digital Out | `SYS_LED_CAN` | Active-LOW status LED `LED31` (sink via `1kΩ`) |
| `GPIO43` | Pin 37 | RMT Ch0 | `ADDR_LED1_DATA` | Addressable RGB Ch1 (`J13.1`, `10kΩ` PD) |
| `GPIO44` | Pin 36 | RMT Ch1 | `ADDR_LED2_DATA` | Addressable RGB Ch2 (`J13.3`, `10kΩ` PD) |
| `GPIO45–46` | Pins 26, 16 | *Strapping* | — | Unconnected |
| `GPIO47` | Pin 24 | Digital Out | `SYS_LED_HB` | Active-LOW status LED `LED32` (sink via `1kΩ`) |
| `GPIO48` | Pin 25 | TWAI TX | `CAN_TX` | To `TCAN1044 TXD` (`10kΩ` PU to `+3V3`) |

---

## 6. Mechanical, PCB Stackup & Enclosure

- **PCB:** **`126.0 × 72.0 mm`** (`R2.0 mm` corners), 4-layer FR-4 (`JLC04161H-7628`, `1 oz` outer / `0.5 oz` inner copper).
- **Mounting Grid:** `H1–H4` (`3.2 mm` NPTH `MountingHole_3.2mm_M3_ISO14580`) on a symmetric **`117.0 × 63.0 mm`** grid (`(4.5, 4.5)`, `(121.5, 4.5)`, `(4.5, 67.5)`, `(121.5, 67.5)`).
- **RF Antenna:** `ESP32-S3-WROOM-1` right-edge antenna tip flush at `x = 126.0 mm` (`x ≥ 120.0 mm`, `y = 27.0..45.0 mm`), inner/outer copper kept clear of keepout zone `y = 12.0..60.0 mm`.
- **Enclosure:** **Custom 3D-printed ASA case** (~`16–18 mm` external height) with right-angle Molex Micro-Fit 3.0 harness cutouts along the top (`J3`, `J4`) and bottom (`J1`, `J11`, `J12`, `J13`) edges and USB-C access on the left edge (`J16`).
