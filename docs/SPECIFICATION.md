# SwitchBot v1.0 — Locked Rev C Engineering Specification

**Target Vehicle:** Jeep Wrangler JK (2007–2018, primary CAN-IHS profile validated on 2011–2018 JK) and general 12V automotive systems  
**Mounting:** Split architecture — In-cab **custom 3D-printed ASA case** (~`16–18 mm` height, **`90.0 × 87.0 mm`** symmetric M3 standoff grid) wired to under-hood IP66 **`Bussmann 15303-2-2-4`** RTMR relay/fuse box  
**Manufacturing:** KiCad 9, 4-layer FR-4 (**`99.0 × 96.0 mm`**, `JLC04161H-7628`, `1 oz` outer / `0.5 oz` inner copper, Green soldermask), JLCPCB Economic PCBA (**`225` SMT parts**: `172` Basic across `30` lines + `53` Extended across `22` lines = `52` BOM lines, plus `6` hand-solder/THT components)  
**Firmware Stack:** ESP-IDF (C/C++) on `ESP32-S3-WROOM-1-N8` (`-40..+85 °C` industrial temp rating — do **not** substitute `+65 °C`-rated `N16R8`)

---

## 1. System Overview & Architecture

SwitchBot v1.0 Rev C eliminates engine-bay thermal/waterproofing failure modes and high-current PROFET board cost by relocating the electronics inside the passenger cabin and driving external IP66 `-40..+125 °C` automotive relays in a **Bussmann `15303-2-2-4` RTMR**:
- **10× unified self-protected outputs** (`SN74AHCT125DR` `5.00V` drivers → `NCV8402ASTT1G` `42V / 2A` automotive SmartFETs w/ dedicated `F.Cu` drain spreaders, rated `≤ 0.5 A/ch` all 10 active continuously @ `+85 °C` cabin ambient / `1.0 A` single-ch intermittent + Green hardware-truth ON LEDs) on a single dual-row select-gold locking Molex Micro-Fit 3.0 TPA header (`J3` `2×5` `OUTPUT 1-10`: Row B `1–5` = `OUT1–OUT5`, Row T `6–10` = `OUT6–OUT10`)
- **8× identical universal tri-state inputs** (Alpine `KAC-001` GND-active, Open, +5V, +12V) + dedicated Ignition/ACC deep-sleep wake (`J11` `2×6` Micro-Fit 3.0)
- **Left-edge side-emitting status LEDs (`PWR`, `CAN`, `HB`):** `LED29/LED31` (`APA1606MGC` Green) and `LED32` (`APA1606SYCK` Amber) w/ `330 Ω` resistors along `x = 1.35 mm`, `y = 58.0 / 64.0 / 70.0 mm` (below USB-C `J16`) for case side-wall viewing; auto-disabled via `V_3V3_BIAS` in deep sleep.
- **Jeep Wrangler JK ISO 11898-3 CAN-IHS (`125 kbps`)** fault-tolerant bus interface (`TJA1055T/3/1J` w/ `5.1kΩ RTH/RTL`, `PESD2CAN` ESD protection, no external jumper) and deep-sleep wake on `RTC_GPIO3` (`J12` `2×2` Micro-Fit 3.0)
- **2× short-proof 5V addressable RGB data channels** (`J13` `2×3` Micro-Fit 3.0: `Pin 1 = D1`, `Pin 3 = D2`, `Pins 2,4–6 = GND`, survives continuous `+16V` / `24V` short-to-battery w/ unclipped `5.00V` HIGH)
- **BLE 5 + Wi-Fi AP web UI** (w/ firmware AP idle timeout) with OTA rollback and native SMD USB-C (`J16`)

```mermaid
flowchart LR
    PWR["External 5A Fuse + 12V Feed (J1 Micro-Fit 2x1)"] --> PROT["SM8S28CA + 1.5A 60V PTC (F1) + B360A-13-F"]
    PROT --> BUCK5["U2 LMR36520 (5.00V V_5V_SYS)"]
    BUCK5 -->|"SS34 OR (w/ USB VBUS)"| BUCK3["U3 TLV62569DBVR (3.33V +3V3)"]
    BUCK3 -->|"Q11 AO3401A (BIAS_EN_N)"| BIAS["V_3V3_BIAS (Sleep Cutoff Rail)"]
    MCU["ESP32-S3-WROOM-1-N8"] -->|"GPIO10..14, 15..18, 21"| AHCT["U16-U18 SN74AHCT125DR (5.00V)"]
    AHCT -->|"1k Gate Drive"| OUT["10x NCV8402ASTT1G SmartFET (J3 2x5)"]
    OUT -->|"Relay Coils / PWM"| RTMR["Under-Hood Bussmann 15303-2-2-4 RTMR"]
    IN["8x Inputs + IGN (J11 2x6)"] -->|"1k 1206 + SMAJ28CA + Divider + BAV99"| MUX["U15 CD74HC4051M96"]
    MUX -->|"GPIO4"| MCU
    IN -->|"IGN: 33k/22k (GPIO5 Wake)"| MCU
    MCU <-->|"TWAI (CAN_TX/RX/EN)"| CAN["TJA1055T/3/1J + 5.1k RTH/RTL + ACT45B + PESD2CAN"]
    CAN <--> JK["Jeep JK CAN-IHS (J12 2x2)"]
    MCU -->|"Q12 RGB_OE_N + U19 AHCT125 + 400R 1206 + US1M/4.60V Shunt/SMBJ6.0A + 50mA PTC"| ARGB["2x Short-Proof 5V RGB (J13 2x3)"]
```

---

## 2. Power Supply, Hardening & Deep-Sleep Architecture

- **Input Protection (`J1` `2×1` Micro-Fit 3.0 `43045-0222`):** Mandatory external **`5A` automotive blade fuse** on vehicle feed → **`SM8S28CA` (`D1`, `6.6 kW` DO-218AB ISO 16750-2 400 ms load-dump TVS w/ 7 non-via-in-pad `GND` thermal/surge vias)** → **`1.5A / 60V` resettable `2920` PTC polyfuse (`F1`, `BSMD2920-150-60V`, `0.74A` hold @ `+85 °C` / `3.0A` trip)** → **`B360A-13-F` (`D31`, `60V 3A` SMA Schottky reverse-battery diode, `Vf ~0.45V` @ `0.5A` for `-40 °C` `6V` cold-crank headroom)** → `100% X7R/C0G` ceramic decoupling (`3× 10µF/50V X7R 1206` `C1/C2/C4`, `2× 100nF/50V X7R` `C3/C5`, plus `1µF 0805 X7R` `C7` on `U2 VCC`).
- **Always-On 5V (`U2` `LMR36520ADDAR`):** **`5.00V` (`5.000V` exact via `R1 120kΩ / R2 30kΩ`)**, feeding `TJA1055T/3/1J` `VCC`, `SN74AHCT125DR` `U16–U19` `VCC`, and `D36` `SS34`.
- **Dual `SS34` OR-ing (`D36/D37`) & 3.3V Sync Buck (`U3` `TLV62569DBVR`):** ORs `V_5V_SYS` and `USB_VBUS` into `V_5V_OR`, stepping down (`Vref = 0.60V`, `R4 100kΩ / R5 22kΩ`) to **`3.327V`** `+3V3` (`L2 = SWPA4018S2R2MT`). Bench USB-C powers logic cleanly without back-feeding 12V.
- **Sleep-Cutoff Bias Rail (`V_3V3_BIAS`, `Q11` `AO3401A`):** Gate driven by `BIAS_EN_N` (`GPIO7`, `R31 100kΩ` pull-up to `+3V3` defaults OFF during reset/deep sleep). Disables static current through `LED29` (`PWR`), `LED31` (`CAN`), `LED32` (`HB`), and `Q12` (`SS8050` `RGB_OE_N` inverter holding `U19 ~OE` at `5.00V` `V_5V_SYS` with `0 µA` `ΔIcc`) during deep sleep.
- **Battery & Thermal Telemetry:** `VBATT_SENSE` (`R8 470kΩ / R9 100kΩ` + `C22 100nF` + `BAV99` `D16` → `GPIO1`); board thermal telemetry uses the ESP32-S3 internal temperature sensor (`GPIO2` unconnected).
- **Deep-Sleep Wake Sources (`< 1 mA` quiescent):** SwitchBot wakes exclusively on **Ignition/ACC (`IGN_SENSE` on `GPIO5`)** and **Jeep `CAN-IHS` bus activity (`CAN_RX` on `RTC_GPIO3`)**; universal inputs `IN1–IN8` do not wake the board from deep sleep. *(Firmware requirement: pulse `CAN_EN` `GPIO41` HIGH once before first deep sleep to clear `TJA1055T/3/1J`'s power-on `PWON` latch on `RXD`.)*
- **Reverse-Battery & Environmental Notes:** `D31` (`B360A-13-F`, `-60V`) protects all SwitchBot logic rails up to `-60V`; external Bussmann RTMR relay coils can conduct through `NCV8402` body diodes during battery reversal, so use **unsuppressed or resistor-suppressed relay coils ONLY** (never diode-shunted relays). Apply **silicone conformal coating** (e.g., MG Chemicals `422C`) after bench verification (masking Micro-Fit headers, USB-C `J16`, and `SW1/SW2`), install a **silicone USB-C dust plug** in `J16`, add a zip-tie strain-relief post behind `J1`, and mount horizontally under the dash with an overhead drip shield.

---

## 3. 10-Channel Self-Protected SmartFET Output Stage (`J3`)

- **Topology (Ch 1–10):** `GPIO` (`100kΩ` PD `R44,47,...,71` to `GND`) → `U16–U18` (`SN74AHCT125DR` on `5.00V` `V_5V_SYS` — buffers/isolates GPIO from SmartFETs) → `1kΩ` gate resistor (`R45,48,...,72`) → `Q1–Q10` (`NCV8402ASTT1G` `42V / 2A` automotive self-protected low-side SmartFET with `F.Cu` drain thermal spreader zones `~18 mm²/ch`, built-in active drain clamp, current limiting, ESD protection, and over-temperature shutdown; rated `≤ 0.5 A/ch` all 10 channels continuous @ `+85 °C` cabin ambient / `1.0 A` single-ch intermittent) + Green `0805` ON LED (`LED33–LED42` w/ `1.2kΩ` `R46,49,...,73` from `5.00V` gate drive).
- **Single Dual-Row TPA Header (`OUTPUT 1-10`, Pin `1` marked on silkscreen):**
  - `J3` (`2×5` Micro-Fit 3.0 `43045-1022`): Row B `Pins 1–5 = OUT_DRAIN_1..5` (`OUT1–OUT5`), Row T `Pins 6–10 = OUT_DRAIN_6..10` (`OUT6–OUT10`). External RTMR relay coils return low-side through `J3` while vehicle chassis/RTMR ground stays wired in the engine bay.

---

## 4. Universal Inputs (`J11`), CAN-IHS (`J12`) & Short-Proof RGB (`J13`)

- **8× Identical Universal Inputs (`J11` `2×6` Micro-Fit 3.0 `43045-1222`, Pin `1` marked):** `Pins 1–8 = IN1–IN8`, `Pin 9 = IGN`, `Pins 10–12 = GND`. Each input has `1kΩ 1206` surge (`R102,98,94,90,86,82,78,74`) → `SMAJ28CA` TVS (`D10..D3`) → `100kΩ` series + `100kΩ` (`+3V3`) / `100kΩ` (`GND`) divider (`R75..R105`) + `10nF` (`C39..C46`) + `BAV99` (`D63..D56`) clamped to shared **`V_ADC_CLAMP`** bus (matched-die Sziklai active clamp: `Q15` `SS8550` + `Q13` `SS8550` + `Q14` `SS8050` w/ `R113 24kΩ`, `R114 100kΩ`, `R115/R116 100kΩ`, `C51 10nF` holding `~2.81V` for `BAV99` headroom) → `U15` (`CD74HC4051M96`) → `GPIO4 (ADC1_CH3)`.
- **Ignition Input (`IGN_TERM`, `J11.9`):** `R110 1kΩ 1206` → `D11 SMAJ28CA` → `R111 33kΩ / R112 22kΩ` (`> 2.50V` down to `~6.8V` cranking) + `C49 100nF` + `BAV99` (`D69` → `V_ADC_CLAMP`) → `GPIO5`.
- **Jeep JK CAN-IHS (`J12` `2×2` Micro-Fit 3.0 `43045-0422`, Pin `1` marked):** `Pin 1 = CANH`, `Pin 2 = CANL`, `Pins 3–4 = GND`. `U14` `TJA1055T/3/1J` (`1=INH, 2=TXD, 3=RXD, 4=~ERR, 5=~STB, 6=EN, 7=WAKE, 8=RTH, 9=RTL, 10=VCC, 11=CANH, 12=CANL, 13=GND, 14=BAT`; `VCC = V_5V_SYS`, `BAT` & `WAKE = V_12V_LOGIC`, `EN+STB = CAN_EN_5V` from `U19`, `TXD = CAN_TX_5V` from `U19` gated by `RGB_OE_N` + `R120 100kΩ` PU, `3.3V` open-drain `RXD` pulled up to `+3V3` via `R121 5.1kΩ` → `GPIO3` `CAN_RX` RTC wake with zero resistive divider sleep draw), integrated ISO 11898-3 `5.1kΩ` termination (`R123/R124` `RTH/RTL`, no external `JP1` jumper), `L3 ACT45B-510` CMC, `2× 100pF/50V C0G` (`C55/C56`), and `D15 PESD2CAN,215` ESD protection array at `J12`.
- **Short-Proof 5V RGB Data (`J13` `2×3` Micro-Fit 3.0 `43045-0622`, Pin `1` marked):** `Pin 1 = RGB_D1_OUT`, `Pin 3 = RGB_D2_OUT`, `Pins 2, 4–6 = GND`. `Q12` (`SS8050` `V_3V3_BIAS → 5.00V RGB_OE_N` w/ `R117 10kΩ`, `R118/R119 100kΩ`) + `U19 SN74AHCT125DR` (`GPIO43/44` w/ `10kΩ` PDs `R40/R41`) → `300Ω + 100Ω 1206` series (`R125+R127`, `R126+R128` = `400Ω`, `0.41 W @ +85 °C`) → `4× US1M` (`D70–D73`, `1000V 1A / 30A I_FSM`) into shared `4.60 V` precision power active shunt (`U20 CJ431` w/ `10kΩ/12kΩ` `R130/R131`, `330Ω` `R129`, `100Ω` surge-limiter `R132`, `100nF` Miller cap `C57`, `10nF` snubber `C58` → `Q16 BCP53-16` `SOT-223` w/ `~32 mm²` `F.Cu` `GND` copper spreader) + `SMBJ6.0A` (`D12`, `6.0V 600W` unidirectional SMB ESD/fast-surge TVS on `0.80 mm` `V_RGB_CLAMP` trunk) → `50mA 60V` resettable `1206` PTC (`F2/F3` `SMD1206P005TF`). Clamps single- and dual-port `+16V` / `24V` short-to-battery faults cleanly (including continuous sub-trip faults) with zero sleep/USB back-feed into `V_5V_SYS`, `<= 14 mA` into `U19`, and unclipped `5.00V` WS2812B HIGH (`~132 ns` rise).

---

## 5. Complete Rev C ESP32-S3-WROOM-1-N8 Pinout (`-40..+85 °C`)

> **Pin Rules Enforced:** Zero ADC2 usage (`GPIO11–20` digital-only); `GPIO26–32` (Flash) & `GPIO35–37` untouched; strapping `GPIO45/46` unconnected.

| GPIO | Module Pin | Peripheral / Domain | Signal Name | Direction / Notes |
| :--- | :--- | :--- | :--- | :--- |
| `GPIO0` | Pin 27 | Strapping / BOOT | `BOOT_N` | Input w/ `10kΩ` PU (`R34`) + tactile `SW1` |
| `GPIO1` | Pin 39 | `ADC1_CH0` | `VBATT_SENSE` | `470kΩ / 100kΩ` (`R8/R9`) + `BAV99` (`D16`) |
| `GPIO2` | Pin 38 | *Unconnected* | — | Unused (`RT1` removed; use ESP32-S3 internal temp sensor) |
| `GPIO3` | Pin 15 | TWAI RX / RTC Wake | `CAN_RX` | From `TJA1055T/3/1J RXD` (`5.1kΩ R121` open-drain PU) + deep-sleep wake |
| `GPIO4` | Pin 4 | `ADC1_CH3` | `MUX1_COM` | Input MUX `U15` (`CD74HC4051M96`) output |
| `GPIO5` | Pin 5 | `ADC1_CH4` / RTC | `IGN_SENSE` | Ignition/ACC wake (`33kΩ / 22kΩ` + `BAV99` `D69`) |
| `GPIO6` | Pin 6 | *Unconnected* | — | Unused (reserved spare RTC GPIO) |
| `GPIO7` | Pin 7 | Digital Out | `BIAS_EN_N` | Active-LOW sleep-cutoff (`Q11` + `Q12` `RGB_OE_N` shifter) |
| `GPIO8–9` | Pins 12, 17 | *Unconnected* | — | Reserved / unused |
| `GPIO10–14` | Pins 18–22 | Digital / LEDC PWM | `OUT1_CTRL` – `OUT5_CTRL` | `SN74AHCT125DR` → `NCV8402ASTT1G` outputs `CH1–5` (`J3.1–5`) |
| `GPIO15–18` | Pins 8–11 | Digital / LEDC PWM | `OUT6_CTRL` – `OUT9_CTRL` | `SN74AHCT125DR` → `NCV8402ASTT1G` outputs `CH6–9` (`J3.6–9`) |
| `GPIO19–20` | Pins 13–14 | Native USB | `USB_DM` / `USB_DP` | Native USB-C (`J16` + `USBLC6-2SC6`) |
| `GPIO21` | Pin 23 | Digital / LEDC PWM | `OUT10_CTRL` | `SN74AHCT125DR` → `NCV8402ASTT1G` output `CH10` (`J3.10`) |
| `GPIO26–32` | — | *Reserved* | — | Internal SPI Flash (DO NOT CONNECT) |
| `GPIO35–37` | Pins 28–30 | *Unconnected* | — | Reserved / unused on `N8` |
| `GPIO38–40` | Pins 31–33 | Digital Out | `MUX_S0` – `MUX_S2` | `U15` channel select (`100kΩ` PD `R37–R39`) |
| `GPIO41` | Pin 34 | Digital Out | `CAN_EN` | `TJA1055T/3/1J` `EN+STB` via `U19` (`10kΩ` PD `R35`) |
| `GPIO42` | Pin 35 | Digital Out | `SYS_LED_CAN` | Active-LOW status LED `LED31` (sink via `330Ω` `R42`) |
| `GPIO43` | Pin 37 | RMT Ch0 | `ADDR_LED1_DATA` | Addressable RGB Ch1 (`J13.1`, `10kΩ` PD `R40`) |
| `GPIO44` | Pin 36 | RMT Ch1 | `ADDR_LED2_DATA` | Addressable RGB Ch2 (`J13.3`, `10kΩ` PD `R41`) |
| `GPIO45–46` | Pins 26, 16 | *Strapping* | — | Unconnected |
| `GPIO47` | Pin 24 | Digital Out | `SYS_LED_HB` | Active-LOW status LED `LED32` (sink via `330Ω` `R43`) |
| `GPIO48` | Pin 25 | TWAI TX | `CAN_TX` | To `TJA1055T/3/1J TXD` via `U19` (`10kΩ` PD `R36`) |

---

## 6. Mechanical, PCB Stackup & Enclosure

- **PCB:** **`99.0 × 96.0 mm`** (`R2.0 mm` corners), 4-layer FR-4 (`JLC04161H-7628`, `1 oz` outer / `0.5 oz` inner copper).
- **Mounting Grid:** `H1–H4` (`3.2 mm` NPTH `MountingHole_3.2mm_M3_ISO14580`) on a symmetric **`90.0 × 87.0 mm`** grid (`(4.5, 4.5)`, `(94.5, 4.5)`, `(4.5, 91.5)`, `(94.5, 91.5)`).
- **RF Antenna:** `ESP32-S3-WROOM-1-N8` right-edge antenna tip flush at `x = 99.0 mm`, inner/outer copper kept clear of keepout zone (`x ≥ 92.5 mm`, `y = 24.0..72.0 mm`).
- **Enclosure & Side Indicators:** **Custom 3D-printed ASA case** (~`16–18 mm` external height) with **screened bottom vent slots**, zip-tie strain-relief post behind `J1`, overhead drip shield (horizontal under-dash mount), right-angle dual-row Molex Micro-Fit 3.0 harness cutouts along the top (`J3`) and bottom (`J1`, `J11`, `J12`, `J13`) edges, USB-C access on the left edge (`J16` at `y = 48.0 mm` + silicone dust plug), and three side-view light openings on the left wall aligned to right-angle SMD LEDs `LED29` (`PWR` Green, `x = 1.35 mm, y = 58.0 mm`), `LED31` (`CAN` Green, `x = 1.35 mm, y = 64.0 mm`), and `LED32` (`HB` Amber, `x = 1.35 mm, y = 70.0 mm`).
