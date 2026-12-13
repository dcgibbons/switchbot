# SwitchBot v1.0 (Rev C)

**Open Source Smart Automotive Power Distribution Controller** using an **in-cab controller (`Hammond 1591XXDFLBK`)** wired cleanly to an under-hood IP66 **Bussmann `15303-2-2-4` RTMR** fuse/relay module (plus optional 2nd RTMR or 12V analog RGBW PWM) for a **Jeep Wrangler JK** and general 12V vehicles.

Licensed under the [MIT License](LICENSE) · Open Source Hardware (`github.com/dcgibbons/switchbot`)

| Top (`126 × 72 mm`, 4-Layer) | Bottom (OSHW Attribution & Solid GND Reference) |
| :---: | :---: |
| ![SwitchBot v1.0 Rev C Top](hardware/docs/pcb_top.png) | ![SwitchBot v1.0 Rev C Bottom](hardware/docs/pcb_bottom.png) |

---

## Capabilities & Hardware Summary

* **Split In-Cab + Under-Hood Architecture:** Keeps the microcontroller, CAN transceiver, input conditioning, USB-C, Qwiic I2C, and status LEDs safely inside the cab (`Hammond 1591XXDFLBK`), while rugged sealed automotive relays and fuses stay under the hood inside a **Bussmann `15303-2-2-4` RTMR** (rated `-40 °C .. +125 °C`, IP66).
* **10× Unified Low-Side Outputs (`OUT1–OUT10`):** `10×` direct-GPIO `CJ2310` (`60V / 3A`) MOSFETs with **`SMAJ33A`** (`33V` unidirectional inductive-kick clamp to `GND` — zero back-feed to `+12V`) and Green hardware-truth gate ON LEDs, split across `J3` (`OUT1–5 + GND`) and `J4` (`OUT6–10 + GND`) on pluggable `3.81 mm` Phoenix Contact `MCV/MC` connectors. Drive up to 10 automotive relay coils (two 5-relay RTMR banks) or LEDC PWM loads such as analog 12V RGBW strips (`CH6–10` / any channel).
* **8× Universal Tri-State Inputs + Ignition Wake:** Auto-detects Open (`1.67V`), GND (`1.11V`, e.g., Alpine `KAC-001` 8-channel controller), +5V (`2.78V`), and +12V switches (`SMAJ24CA` TVS + `100kΩ/100kΩ/100kΩ` divider + `BAT54S` clamps to `Q13` `SS8550` `V_ADC_CLAMP` rail -> `CD74HC4051M96` ADC mux), with `8× 1N4148WS` + `47kΩ/BAT54S` + `MCP6541` micropower comparator RTC wake (`GPIO6`) and dedicated Ignition/ACC wake (`GPIO5`).
* **Ultra-Low Deep Sleep (`V_3V3_BIAS` Sleep Cutoff):** High-side P-FET `Q11` (`AO3401A`, controlled by `BIAS_EN_N` `GPIO7`) removes power from status LEDs, board NTC divider, and `Q12` (`CJ2310` `5.17V` `RGB_OE_N` shifter for `SN74AHCT1G125DBVR` `~OE`) during deep sleep, while `TLV62569DBVR` + `LMR36520ADDAR` hold logic rails cleanly (`0 µA` `+3V3` back-feed via `Q13` `V_ADC_CLAMP`).
* **Classic CAN 2.0 Interface (`25 kbps – 1 Mbps`):** TI `TCAN1044VDRQ1` (`CAN_RX` on `RTC_GPIO3` for deep-sleep WUP wake) + `ACT45B-510` common-mode choke + `PESD2CAN` ESD + switchable symmetric split termination (`2×2` `JP1`: `62Ω–JP1–62Ω` + `4.7 nF` `C48` center-tap capacitor, **open by default** with zero bus loading), software-configurable for Jeep JK **CAN-IHS (`125 kbps`)**, Jeep JK **CAN-C (`500 kbps`)**, or J1939 (`250 kbps`).
* **2× 5V Addressable RGB + Qwiic I2C + USB-C + BLE/Wi-Fi:** `ESP32-S3-WROOM-1-N8` (drop-in compatible w/ `N16R8`), SMD USB-C (`TYPE-C-31-M-12` + `USBLC6-2SC6`), `J17` 3.3V Qwiic/STEMMA-QT I2C (`SM04B-SRSS-TB`), and `J13` dual 5V level-shifted addressable LED data (`D1 / G / D2 / G`).

---

## How to Build SwitchBot v1.0 Rev C

### Step 1 — Order the PCB & SMT Assembly

Grab the verified manufacturing bundle from `make release` (`dist/switchbot-v1.0-revC.zip`, built from `hardware/fab/`) or regenerate it locally (see [Building Fab Outputs Locally](#building-fab-outputs-locally)).

#### Option A: JLCPCB Economic PCBA *(Recommended — Single Build Path)*
1. Upload **`hardware/fab/switchbot-revC-gerbers.zip`** with these PCB options:
   * **Layers / Thickness:** 4-layer FR-4, `1.6 mm` (`126.0 × 72.0 mm`)
   * **Stackup:** **`JLC04161H-7628`** (`1 oz` outer copper / `0.5 oz` inner copper)
   * **Surface Finish / Mask:** HASL (or ENIG) + **Green soldermask** (`J16` `0.200 mm` pad clearance requires standard Green)
   * Enable **PCB Assembly → Economic PCBA → Top Side Only**, then upload:
     * BOM: **`hardware/fab/jlc-bom.csv`** (**`218` SMT parts**: `155` Basic + `63` Extended across `51` lines)
     * CPL: **`hardware/fab/jlc-cpl.csv`**
3. **Always inspect JLCPCB's 2D component placement preview** before checkout — verify orientations on `C1`, `SW1/SW2` (`C318884`), `J16` (`C165948`), `J17` (`C160404`), `U3` (`C141836`), `U25` (`C80839`), diodes, and LEDs.

#### Option B: MacroFab (Turnkey / US Assembly)
* Upload **`hardware/fab/switchbot-revC-gerbers.zip`** and **`hardware/fab/switchbot-revC.XYRS`** (tab-delimited mils from bottom-left origin; `226` component rows).

---

### Step 2 — Source & Hand-Solder the 8 Off-SMT Components + Enclosure

Only **8 components per board** are hand-soldered ([`docs/BOM.csv`](docs/BOM.csv)), and ready-to-paste Mouser BOMs (including Phoenix Contact mating wire plugs and the `Hammond 1591XXDFLBK` flanged enclosure) are included in [`hardware/fab/mouser-1board.csv`](hardware/fab/mouser-1board.csv) and [`hardware/fab/mouser-2boards.csv`](hardware/fab/mouser-2boards.csv):

| Qty | RefDes | Part / Value | Manufacturer / MPN | Mouser PN | Role / Notes |
|---:|---|---|---|---|---|
| `1` | `U1` | `ESP32-S3-WROOM-1-N8` | Espressif `ESP32-S3-WROOM-1-N8` | `356-ESP32-S3WROOM1N8` | Main MCU (`N8` / `N16R8` drop-in) |
| `2` | `J1, J12` | 3-pos `3.81 mm` vertical pluggable header | Phoenix `1803439` (`MCV 1,5/ 3-G-3,81`) + `1803581` plug | `651-1803439` / `651-1803581` | `J1` (`12V/G/G`), `J12` (`CAN H/L/G`) |
| `2` | `J3, J4` | 6-pos `3.81 mm` vertical pluggable header | Phoenix `1803468` (`MCV 1,5/ 6-G-3,81`) + `1803617` plug | `651-1803468` / `651-1803617` | `J3` (`OUT1–5 + G`), `J4` (`OUT6–10 + G`) |
| `1` | `J11` | 10-pos `3.81 mm` vertical pluggable header | Phoenix `1803507` (`MCV 1,5/10-G-3,81`) + `1803659` plug | `651-1803507` / `651-1803659` | `IN1–8`, `IGN`, `G` |
| `1` | `J13` | 4-pos `3.81 mm` vertical pluggable header | Phoenix `1803442` (`MCV 1,5/ 4-G-3,81`) + `1803594` plug | `651-1803442` / `651-1803594` | Dual 5V Addr RGB (`D1 / G / D2 / G`) |
| `1` | `JP1` | `2.54 mm` 2×2 male header + 2× shunts | Amphenol `67996-104HLF` + 2× TE `881545-2` | `649-67996-104HLF` / `571-881545-2` (×2) | CAN symmetric split term (**leave OPEN** on vehicle tap) |
| `1` | — | Flanged ABS enclosure (`152.4 × 82.4 × 47.8 mm`) | Hammond `1591XXDFLBK` | `546-1591XXDFLBK` | Direct PCB mount onto `114.75 × 54.25 mm` bosses |

---

### Step 3 — Under-Hood Bussmann `15303-2-2-4` RTMR & In-Cab Wiring

* **In-Cab Controller (`Hammond 1591XXDFLBK`):** Mount PCB onto the `114.75 × 54.25 mm` corner bosses (`4× M3` / `#4 × 1/4"` screws at `(5.625, 8.875)`, `(120.375, 8.875)`, `(5.625, 63.125)`, `(120.375, 63.125)`). Route `MC 1,5/...-ST-3,81` harnesses cleanly through grommeted enclosure slots.
* **Under-Hood Relay/Fuse Box (`Bussmann 15303-2-2-4` RTMR):** Mount in engine bay with Delphi Metri-Pack 280 sealed terminals/seals. Wire relay coil `+86` (or `85`) feeds to fused ignition/battery power inside the RTMR, and run up to 5 coil return trigger wires (`~150–250 mA` each) per `18–20 AWG` harness through the firewall grommet to `J3` (`OUT1–5`) and optionally a second RTMR to `J4` (`OUT6–10`).
* **Controller Power Feed (`J1`):** Tap a **5A–10A fused** cab battery feed (board itself has onboard `2A 63V` `F1` fuse + `SMDJ24CA` load-dump TVS + `SS36C` reverse-polarity diode) and solid chassis `GND` (`18 AWG`).

---

### Step 4 — Vehicle CAN Tap (Jeep Wrangler JK)

* **CAN-IHS (`125 kbps`, zero wire cutting):** Build a **Radio `C2` 22-pin gray connector** pass-through T-harness behind the center bezel (`Pin 13 = CAN IHS+` White/Gray, `Pin 2 = CAN IHS-` White/Orange—always meter/verify pinout for your JK model year), or splice directly into the dash harness. *(Note: Jeep JK does **not** use a modular plug-in CAN star connector hub—those are 2018+ JL/JT only.)*
* **OBD-II Note:** An OBD-II pass-through Y-cable gives **`500 kbps` CAN-C** (RPM, speed, gear, ignition) only—exterior lights (high beams), doors, and EVIC messages live on **`125 kbps` CAN-IHS**.
* **Wiring:** Connect twisted `20–22 AWG` pair + `GND` to `J12` (`H / L / G`). Keep **`JP1` OPEN** when tapping an already-terminated vehicle bus.

---

### Step 5 — Assembly & Bench Bring-Up Checklist

1. **USB-C only (NO 12V connected):** Verify `PWR` LED (`LED29` once `BIAS_EN_N` low or `+3V3` `3.33V` from `U3`), USB enumeration (`GPIO19/20`), and flash firmware.
2. **Current-limited 12V bench supply (`0.5A` limit):** Verify `V_12V_LOGIC`, `V_5V_SYS` (`5.17V` `U2`), `V_5V_OR` (`SS34`), `+3V3` (`3.33V` `U3`), `V_3V3_BIAS` (`Q11`), and `OUT1–OUT10` low-side sinking with a test LED/relay before connecting to vehicle power.
3. **Vehicle CAN:** Boot firmware in **`TWAI_MODE_LISTEN_ONLY`** initially so bring-up code cannot disturb the Jeep bus.

---

## Building Fab Outputs Locally

```bash
make check-parts   # Live-verify all LCSC part numbers & stock against JLCPCB API
make fab           # Live partcheck + zone fill + ERC/DRC + Gerbers/drills + BOM/CPL/XYRS + PDFs + renders
make fab-offline   # Same pipeline skipping network LCSC lookup
make release       # Package verified outputs into dist/switchbot-v1.0-revC.zip
```

## Repository Layout

* [docs/SPECIFICATION.md](docs/SPECIFICATION.md) — Rev C hardware & firmware architecture, GPIO map, and electrical spec
* [docs/BOM.csv](docs/BOM.csv) — Master `216`-component BOM (`208` JLCPCB SMT + `8` hand-solder/THT)
* [hardware/](hardware/README.md) — KiCad 9 schematic, 4-layer PCB layout, automation scripts, and fabrication outputs
* [firmware/](firmware/README.md) — ESP-IDF (C/C++) firmware (NimBLE, TWAI CAN, RMT/LEDC PWM, rule engine, OTA)
* [app/](app/README.md) — Companion mobile BLE app
* [LICENSE](LICENSE) — MIT License
