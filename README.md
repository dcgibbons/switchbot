# SwitchBot v1.0 (Rev C)

**Open Source Smart Automotive Power Distribution Controller** using a slim **in-cab controller** (for a **custom 3D-printed ASA case**, ~`16–18 mm` height) wired cleanly to an under-hood IP66 **Bussmann `15303-2-2-4` RTMR** fuse/relay module (plus optional 2nd RTMR or 12V analog RGBW PWM) for a **Jeep Wrangler JK** and general 12V vehicles.

Licensed under the [MIT License](LICENSE) · Open Source Hardware (`github.com/dcgibbons/switchbot`)

| Top (`126 × 72 mm`, 4-Layer) | Bottom (OSHW Attribution & Solid GND Reference) |
| :---: | :---: |
| ![SwitchBot v1.0 Rev C Top](hardware/docs/pcb_top.png) | ![SwitchBot v1.0 Rev C Bottom](hardware/docs/pcb_bottom.png) |

---

## Capabilities & Hardware Summary

* **Split In-Cab + Under-Hood Architecture:** Keeps the microcontroller, CAN transceiver, input conditioning, USB-C, and status LEDs safely inside the cab (`custom 3D-printed ASA case`), while rugged sealed automotive relays and fuses stay under the hood inside a **Bussmann `15303-2-2-4` RTMR** (rated `-40 °C .. +125 °C`, IP66).
* **10× Unified Low-Side Outputs (`OUT1–OUT10`):** `10×` direct-GPIO `CJ2310` (`60V / 3A`) MOSFETs with **`SMAJ33A`** (`33V` unidirectional inductive-kick clamp to `GND` — zero back-feed to `+12V`) and Green hardware-truth gate ON LEDs, split across `J3` (`OUT1–5 + G`) and `J4` (`OUT6–10 + G`) on **right-angle locking Molex Micro-Fit 3.0** connectors (`43650-0600`). Drive up to 10 automotive relay coils (two 5-relay RTMR banks) or LEDC PWM loads such as analog 12V RGBW strips (`CH6–10` / any channel).
* **8× Universal Tri-State Inputs + Ignition Wake:** Auto-detects Open (`1.67V`), GND (`1.11V`, e.g., Alpine `KAC-001` 8-channel controller), +5V (`2.78V`), and +12V switches (`SMAJ24CA` TVS + `100kΩ/100kΩ/100kΩ` divider + `BAT54S` clamps to matched-die temperature-compensated Sziklai `Q13/Q14/Q15` `V_ADC_CLAMP` rail -> `CD74HC4051M96` ADC mux), with `8× 1N4148WS` + `47kΩ/BAT54S` + `MCP6541` micropower comparator RTC wake (`GPIO6`) and dedicated Ignition/ACC wake (`GPIO5`).
* **Ultra-Low Deep Sleep (`V_3V3_BIAS` Sleep Cutoff):** High-side P-FET `Q11` (`AO3401A`, controlled by `BIAS_EN_N` `GPIO7`) removes power from status LEDs, board NTC divider, and `Q12` (`CJ2310` `5.17V` `RGB_OE_N` shifter for `SN74AHCT1G125DBVR` `~OE`) during deep sleep, while `TLV62569DBVR` + `LMR36520ADDAR` hold logic rails cleanly (`0 µA` `+3V3` back-feed via `Q13/Q14/Q15` `V_ADC_CLAMP`).
* **Classic CAN 2.0 Interface (`25 kbps – 1 Mbps`):** TI `TCAN1044VDRQ1` (`CAN_RX` on `RTC_GPIO3` for deep-sleep WUP wake) + `ACT45B-510` common-mode choke + `PESD2CAN` ESD + switchable symmetric split termination (`2×2` `JP1`: `62Ω–JP1–62Ω` + `4.7 nF` `C49` center-tap capacitor, **open by default** with zero bus loading), software-configurable for Jeep JK **CAN-IHS (`125 kbps`)**, Jeep JK **CAN-C (`500 kbps`)**, or J1939 (`250 kbps`).
* **2× 5V Addressable RGB + USB-C + BLE/Wi-Fi:** `ESP32-S3-WROOM-1-N8` (drop-in compatible w/ `N16R8`), SMD USB-C (`TYPE-C-31-M-12` + `USBLC6-2SC6`), and `J13` dual 5V level-shifted addressable LED data (`D1 / G / D2 / G`) on a uniquely keyed 4-pin Molex Micro-Fit 3.0 right-angle header. Every external harness (`1×2`, `1×3`, `1×4`, `1×6`, `1×10`) has a distinct pin count for foolproof keying.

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
     * BOM: **`hardware/fab/jlc-bom.csv`** (**`219` SMT parts**: `157` Basic + `62` Extended across `50` lines)
     * CPL: **`hardware/fab/jlc-cpl.csv`**
3. **Always inspect JLCPCB's 2D component placement preview** before checkout — verify orientations on `C1`, `SW1/SW2` (`C318884`), `J16` (`C165948`), `U3` (`C141836`), `U25` (`C80839`), diodes, and LEDs.

#### Option B: MacroFab (Turnkey / US Assembly)
* Upload **`hardware/fab/switchbot-revC-gerbers.zip`** and **`hardware/fab/switchbot-revC.XYRS`** (tab-delimited mils from bottom-left origin; `227` component rows).

---

### Step 2 — Source & Hand-Solder the 8 Off-SMT Components + Connector Harnesses

Only **8 components per board** are hand-soldered ([`docs/BOM.csv`](docs/BOM.csv)), and ready-to-paste Mouser BOMs (including Molex Micro-Fit 3.0 right-angle headers, locking receptacle housings, and `43030-0007` 24–20 AWG crimp terminals) are included in [`hardware/fab/mouser-1board.csv`](hardware/fab/mouser-1board.csv) and [`hardware/fab/mouser-2boards.csv`](hardware/fab/mouser-2boards.csv):

| Qty | RefDes | Part / Value | Manufacturer / MPN | Mouser PN | Role / Notes |
|---:|---|---|---|---|---|
| `1` | `U1` | `ESP32-S3-WROOM-1-N8` | Espressif `ESP32-S3-WROOM-1-N8` | `356-ESP32-S3WROOM1N8` | Main MCU (`N8` / `N16R8` drop-in) |
| `1` | `J1` | 2-pos `3.00 mm` R/A Micro-Fit 3.0 header | Molex `43650-0200` + `43645-0200` plug | `538-43650-0200` / `538-43645-0200` | Logic +12V PWR (`12V / G`, `8.5 A`/pin) |
| `2` | `J3, J4` | 6-pos `3.00 mm` R/A Micro-Fit 3.0 header | Molex `43650-0600` + `43645-0600` plug | `538-43650-0600` / `538-43645-0600` | `J3` (`OUT1–5 + G`), `J4` (`OUT6–10 + G`) |
| `1` | `J11` | 10-pos `3.00 mm` R/A Micro-Fit 3.0 header | Molex `43650-1000` + `43645-1000` plug | `538-43650-1000` / `538-43645-1000` | `IN1–8`, `IGN`, `G` |
| `1` | `J12` | 3-pos `3.00 mm` R/A Micro-Fit 3.0 header | Molex `43650-0300` + `43645-0300` plug | `538-43650-0300` / `538-43645-0300` | `CAN-IHS` (`H / L / G`) |
| `1` | `J13` | 4-pos `3.00 mm` R/A Micro-Fit 3.0 header | Molex `43650-0400` + `43645-0400` plug | `538-43650-0400` / `538-43645-0400` | Dual 5V Addr RGB (`D1 / G / D2 / G`) |
| `40` | *(crimp)* | Micro-Fit 3.0 female crimp contact (24–20 AWG) | Molex `43030-0007` | `538-43030-0007` | `31` pins used across `J1/J3/J4/J11/J12/J13` + `9` spares |
| `1` | `JP1` | `2.54 mm` 2×2 male header + 2× shunts | Amphenol `67996-104HLF` + 2× TE `881545-2` | `649-67996-104HLF` / `571-881545-2` (×2) | CAN symmetric split term (**leave OPEN** on vehicle tap) |

---

### Step 3 — Under-Hood Bussmann `15303-2-2-4` RTMR & In-Cab Wiring

* **In-Cab Controller (Custom 3D-Printed ASA Case):** Mount the `126.0 × 72.0 mm` PCB on its symmetric `117.0 × 63.0 mm` M3 standoffs (`4.5 mm` corner insets at `(4.5, 4.5)`, `(121.5, 4.5)`, `(4.5, 67.5)`, `(121.5, 67.5)`). All 6 Molex Micro-Fit 3.0 harnesses plug horizontally into the top and bottom walls with positive locking latches; USB-C exits the left wall and ESP32-S3 antenna sits at the right edge (`x = 126.0 mm`).
* **Under-Hood Relay/Fuse Box (`Bussmann 15303-2-2-4` RTMR):** Mount in engine bay with Delphi Metri-Pack 280 sealed terminals/seals. Wire relay coil `+86` (or `85`) feeds to fused ignition/battery power inside the RTMR, and run up to 5 coil return trigger wires (`~150–250 mA` each) per **`20 AWG`** harness (`43030-0007` terminals, rated `24–20 AWG`) through the firewall grommet to `J3` (`OUT1–5`) and optionally a second RTMR to `J4` (`OUT6–10`).
* **Controller Power Feed (`J1`):** Tap a **5A–10A fused** cab battery feed (board itself has onboard `2A 63V` `F1` fuse + `SMDJ24CA` load-dump TVS + `SS36C` reverse-polarity diode) and solid chassis `GND` using **`20 AWG`** wire (`43030-0007`, rated `24–20 AWG` / `8.5 A` per pin).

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
* [docs/BOM.csv](docs/BOM.csv) — Master `227`-component BOM (`219` JLCPCB SMT + `8` hand-solder/THT)
* [hardware/](hardware/README.md) — KiCad 9 schematic, 4-layer PCB layout, automation scripts, and fabrication outputs
* [firmware/](firmware/README.md) — ESP-IDF (C/C++) firmware (NimBLE, TWAI CAN, RMT/LEDC PWM, rule engine, OTA)
* [app/](app/README.md) — Companion mobile BLE app
* [LICENSE](LICENSE) — MIT License
