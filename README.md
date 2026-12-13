# SwitchBot v1.0 (Rev B)

**Open Source Smart Automotive Power Distribution Module (PDM)** designed for engine-bay mounting in a **Jeep Wrangler JK** (and general 12V vehicles).

Licensed under the [MIT License](LICENSE) · Open Source Hardware (`github.com/dcgibbons/switchbot`)

| Top (`100 × 100 mm`, 4-Layer) | Bottom (Exposed Bus Bars & OSHW Badge) |
| :---: | :---: |
| ![SwitchBot v1.0 Rev B Top](hardware/docs/pcb_top.png) | ![SwitchBot v1.0 Rev B Bottom](hardware/docs/pcb_bottom.png) |

---

## Capabilities & Hardware Summary

* **8× Solid-State High-Side Outputs (Infineon PROFET):** 6× 15A nominal (`BTS7004-1EPP`) + 2× 25–30A nominal (`BTS50015-1TAD`), single-wire `+12V OUT` terminals (`J3` CH1–CH6, `J4` CH7–CH8), PWM dimming/strobe, capacitive soft-start, per-channel `IS` current sensing, and electronic short/over-temp protection.
* **8× Universal Tri-State Inputs + Ignition Wake:** Auto-detects Open, GND (e.g., Alpine KAC-001 8-channel controller), +5V, and +12V switches (`BAV99` clamps), with `8× 1N4148WS` + `MCP6541` micropower comparator RTC wake (`~81 µA` deep sleep) and a dedicated Ignition/ACC wake terminal.
* **Classic CAN 2.0 Interface (`25 kbps – 1 Mbps`):** TI `TCAN1044VDRQ1` + `ACT45B-510` common-mode choke + `PESD2CAN` ESD + switchable split termination (`JP1`, open by default) with deep-sleep Wake-Up Pattern (WUP) support—software-configurable for Jeep JK **CAN-IHS (`125 kbps`)**, Jeep JK **CAN-C / OBD-II (`500 kbps`)**, or J1939 (`250 kbps`).
* **RGB Lighting & Shows:** Consolidated `J13` dual 5V level-shifted addressable channels (`SN74AHCT1G125DBVR` + `AO3400A` `/OE` gate + `1.1A` PTC + `USBLC6-2SC6`), plus 1× 4-channel analog 12V RGBW zone (`J15`) protected by a 7th JLCPCB-placed **`BTS7004-1EPP`** solid-state eFuse (`U21`) + **`4× AO3400A`** low-side PWM MOSFETs.
* **Wireless & USB-C:** `ESP32-S3-WROOM-1-N8` (drop-in compatible w/ `N16R8`) with BLE 5, on-demand Wi-Fi SoftAP web UI, JLCPCB-placed SMD USB-C (`TYPE-C-31-M-12` + `USBLC6-2SC6`), and OTA rollback support.
* **Collapsed 2-IC Power Tree:** `LMR36520ADDAR` 65V buck (`5.17V_SYS`) → switched `AO3401A/AO3400A` (`V_5V_AUX`) & dual `SS34` OR → `SY8089AAAC` (`3.33V`), `SMDJ24CA` load-dump protection, `SS36C` reverse-battery protection, Camp Mode timeout, and 11.8V low-voltage cutoff.
* **Visual & Telemetry Diagnostics:** Compact clear-lid IP67 enclosure (`Hammond 1554H2GYCL`) exposing 8× Green hardware-truth output ON LEDs, 8× Red fault LEDs (`74HC595D`), and 5× system status LEDs (`PWR`, `CAN`, `BLE`, `FLT`, `HB`), plus live per-channel Amps, `VBATT`, and power-stage NTC temperature.

---

## How to Build SwitchBot v1.0 Rev B

### Step 1 — Order the PCB & SMT Assembly

Grab the verified manufacturing bundle from `make release` (`dist/switchbot-v1.0-revB.zip`, built from `hardware/fab/`) or regenerate it locally (see [Building Fab Outputs Locally](#building-fab-outputs-locally)).

#### Option A: JLCPCB Economic PCBA *(Recommended — 100×100 mm Discount Tier!)*
1. Upload **`hardware/fab/switchbot-revB-gerbers.zip`** with these PCB options:
   * **Layers / Thickness:** 4-layer FR-4, `1.6 mm` (`100.0 × 100.0 mm`)
   * **Stackup:** **`JLC04161H-7628`** (`1 oz` outer copper / `0.5 oz` inner copper)
   * **Finish / Mask:** Green or Matte-Black soldermask (`B.Mask` openings expose high-current `+12V` and `OUT` trunks on the back)
2. Enable **PCB Assembly → Economic PCBA → Top Side Only**, then upload:
   * BOM: **`hardware/fab/jlc-bom.csv`** (**`266` SMT parts**: `228` Basic + `38` Extended across `19` lines)
   * CPL: **`hardware/fab/jlc-cpl.csv`** (or run `python3 hardware/scripts/build_fab.py --standard-pcba` if you want JLCPCB Standard PCBA to also place `U1` `C2913198`)
3. **Always inspect JLCPCB's 2D component placement preview** before checkout — verify orientations on `C1`, `SW1/SW2` (`C318884`), `J16` (`C165948`), `U3` (`C78988`), `U25` (`C80839`), diodes, and LEDs.

#### Option B: MacroFab (Turnkey / US Assembly)
* Upload **`hardware/fab/switchbot-revB-gerbers.zip`** and **`hardware/fab/switchbot-revB.XYRS`** (tab-delimited mils from bottom-left origin; `278` component rows).

---

### Step 2 — Source & Hand-Solder the 12 Off-SMT Components

With `J16` (USB-C), `F2`, and `U21` (solid-state RGBW eFuse) now SMT-placed and outputs consolidated to single-wire `+12V OUT` terminals, only **12 components per board** are hand-soldered ([`docs/BOM.csv`](docs/BOM.csv)):

| Qty | RefDes | Part / Value | Manufacturer / MPN | Role / Notes |
|---:|---|---|---|---|
| `1` | `U1` | `ESP32-S3-WROOM-1-N8` | Espressif `ESP32-S3-WROOM-1-N8` | Main MCU (`N8` / `N16` / `N16R8` drop-in compatible; SMT w/ `--standard-pcba`) |
| `2` | `U12, U13` | `BTS50015-1TAD` (`TO-263-7`) | Infineon `BTS500151TADATMA2` | CH7–CH8 30A PROFETs (`BTS500251TADATMA2` 25A drop-in alternate) |
| `1` | `J3` | 6-pos `5.08 mm` screw terminal | Degson `DG129-5.08-06P` / Phoenix `MKDS-3-6-5.08` | Single-wire `+12V OUT` for `CH1–CH6` (left-to-right) |
| `1` | `J4` | 2-pos `7.62 mm` screw terminal | Phoenix Contact `MKDS 5/ 2-7,62 (1868076)` | Single-wire `+12V OUT` for `CH7–CH8` (left-to-right) |
| `1` | `J11` | 10-pos `3.81 mm` screw terminal | Degson `DG128-3.81-10P` / Phoenix `MKDS-1-10-3.81` | `IN1–8`, `IGN`, `G` |
| `1` | `J12` | 3-pos `3.81 mm` screw terminal | Degson `DG128-3.81-03P` / Phoenix `MKDS-1-3-3.81` | CAN-IHS bus (`H / L / G`) |
| `1` | `J13` | 6-pos `3.81 mm` screw terminal | Degson `DG128-3.81-06P` / Phoenix `MKDS-1-6-3.81` | Dual 5V Addr RGB (`5V1 / D1 / G1 / 5V2 / D2 / G2`, left edge) |
| `1` | `J15` | 5-pos `5.08 mm` screw terminal | Degson `DG129-5.08-05P` / Phoenix `MKDS-1,5-5-5.08` | 12V RGBW zone (`12V / R / G / B / W`) |
| `1` | `JP1` | `2.54 mm` 1×2 male pin header | Generic `HDR-2.54-1x2` + jumper shunt | CAN 124Ω split termination (**leave OPEN** on vehicle tap) |
| `2` | `J1, J2` | M6 stud hardware (`6.4 mm` hole) | M6 brass / silicon-bronze bolt + Belleville washer + locknut | Main `+12V` and `GND` 100A battery studs |

---

### Step 3 — Enclosure, Main Fuse & Waterproof Harness

Built around a compact IP67 polycarbonate box with **zero galvanized steel inner plate**:

* **Enclosure:** **Hammond `1554H2GYCL`** (`180 × 120 × 60 mm`, clear polycarbonate lid, IP67 EPDM gasket) + **`1554FT`** external mounting feet + `4× M3 × 6–8 mm` self-tapping/standoff screws directly into the plastic corner bosses (`H1–H4` at `(4.5, 4.5)`, `(95.5, 4.5)`, `(4.5, 95.5)`, `(95.5, 95.5)`).
* **External Main Fuse *(REQUIRED)*:** Install a **waterproof 100A ANL or MIDI fuse holder + 100A fuse** within 18 inches of the vehicle battery `+` post using **`4–6 AWG`** primary cable and M6 heat-shrink ring lugs.
* **Chassis Grounding:** Because `J3` and `J4` provide single-wire `+12V OUT`, ground accessories cleanly to a chassis/frame ground lug or `J2` M6 `GND` stud / external ground bus.
* **Sidewall Cable Glands & Condensation Control:** Fit IP68 multi-hole / round cable glands and **`1× M12` IP68 ePTFE breather vent plug** in a lower sidewall.

---

### Step 4 — Vehicle CAN Tap (Jeep Wrangler JK)

* **CAN-IHS (`125 kbps`, zero wire cutting):** Build a **Radio `C2` 22-pin gray connector** pass-through T-harness behind the center bezel (`Pin 13 = CAN IHS+` White/Gray, `Pin 2 = CAN IHS-` White/Orange—always meter/verify pinout for your JK model year), or splice directly into the dash harness. *(Note: Jeep JK does **not** use a modular plug-in CAN star connector hub—those are 2018+ JL/JT only.)*
* **OBD-II Note:** An OBD-II pass-through Y-cable gives **`500 kbps` CAN-C** (RPM, speed, gear, ignition) only—exterior lights (high beams), doors, and EVIC messages live on **`125 kbps` CAN-IHS**.
* **Wiring:** Run a twisted `20–22 AWG` pair + `GND` through the firewall grommet to `J12` (`H / L / G`). Keep **`JP1` OPEN** when tapping an already-terminated vehicle bus.

---

### Step 5 — Assembly & Bring-Up Safety Checklist (Read Before Powering On!)

1. **Soldering `U12`/`U13` (`BTS50015-1TAD`) & `U1` (`ESP32-S3`):** `U12`/`U13` sit on large `100A` copper pours. Pre-warm the board on a **`130–150 °C` hot plate / preheater** alongside hot air (or use an 80W+ wide chisel tip) so thermal pads wet cleanly without lifting traces.
2. **Reinforce Exposed `B.Mask` Bus Bars (`> 40A` Continuous Loads):** Flood the exposed `B.Mask` `+12V` horizontal strip and `CH7`/`CH8` drain bars on the bottom layer with solder—or solder a flattened **`10–12 AWG` bare copper wire** along the `+12V` bar if running `60–100A` continuous.
3. **3-Stage Bench Bring-Up Order:**
   1. **USB-C only (NO 12V connected):** Verify `PWR` LED, `+3V3` rail (`3.33V` from `U3`), USB enumeration (`GPIO19/20`), and flash firmware.
   2. **Current-limited 12V bench supply (`0.5A` limit or `5A` inline fuse):** Verify `V_12V_LOGIC`, `V_5V_SYS` (`5.17V` `U2`), switched `V_5V_AUX` (`Q6/Q7`), `+3V3` (`U3`), and zero hot spots before connecting a car battery.
   3. **Vehicle CAN:** Boot firmware in **`TWAI_MODE_LISTEN_ONLY`** initially so bring-up code cannot disturb the Jeep bus.

---

## Building Fab Outputs Locally

```bash
make check-parts   # Live-verify all LCSC part numbers & stock against JLCPCB API
make fab           # Live partcheck + zone fill + ERC/DRC + Gerbers/drills + BOM/CPL/XYRS + PDFs + renders
make fab-offline   # Same pipeline skipping network LCSC lookup
make release       # Package verified outputs into dist/switchbot-v1.0-revB.zip
```

## Repository Layout

* [docs/SPECIFICATION.md](docs/SPECIFICATION.md) — Rev B hardware & firmware architecture, pinout, and power budget
* [docs/BOM.csv](docs/BOM.csv) — Master `278`-component BOM (`266` JLCPCB SMT + `12` hand-solder/THT)
* [docs/REV_B_ROADMAP.md](docs/REV_B_ROADMAP.md) — Rev A -> Rev B cost-reduction engineering rationale
* [hardware/](hardware/README.md) — KiCad 9 schematic, 4-layer PCB layout, automation scripts, and fabrication outputs
* [firmware/](firmware/README.md) — ESP-IDF (C/C++) firmware (NimBLE, TWAI CAN, RMT/LEDC RGB, rule engine, OTA)
* [app/](app/README.md) — Companion mobile BLE app
* [LICENSE](LICENSE) — MIT License
