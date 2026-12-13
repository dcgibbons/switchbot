# SwitchBot v1.0 (Rev A)

**Open Source Smart Automotive Power Distribution Module (PDM)** designed for engine-bay mounting in a **Jeep Wrangler JK** (and general 12V vehicles).

Licensed under the [MIT License](LICENSE) · Open Source Hardware (`github.com/dcgibbons/switchbot`)

| Top (`150 × 100 mm`, 4-Layer) | Bottom (Exposed Bus Bars & OSHW Badge) |
| :---: | :---: |
| ![SwitchBot v1.0 Rev A Top](hardware/docs/pcb_top.png) | ![SwitchBot v1.0 Rev A Bottom](hardware/docs/pcb_bottom.png) |

---

## Capabilities & Hardware Summary

* **8× Solid-State High-Side Outputs (Infineon PROFET):** 6× 15A nominal (`BTS7004-1EPP`) + 2× 25–30A nominal (`BTS50015-1TAD`), supporting LEDC PWM dimming/strobe, capacitive soft-start, per-channel `IS` current sensing, and resettable electronic short/over-temp protection.
* **8× Universal Tri-State Inputs + Ignition Wake:** Auto-detects Open, GND (e.g., Alpine KAC-001 8-channel controller), +5V, and +12V switches, with `BAT54A` + `LM393` comparator RTC wake and a dedicated Ignition/ACC wake terminal.
* **Classic CAN 2.0 Interface (`25 kbps – 1 Mbps`):** TI `TCAN1044VDRQ1` + `ACT45B-510` common-mode choke + `PESD2CAN` ESD + switchable split termination (`JP1`, open by default) with deep-sleep Wake-Up Pattern (WUP) support—software-configurable for Jeep JK **CAN-IHS (`125 kbps`)**, Jeep JK **CAN-C / OBD-II (`500 kbps`)**, or J1939 (`250 kbps`).
* **RGB Lighting & Shows:** 2× protected 5V level-shifted addressable data channels (`SN74AHCT1G125DBVR` + `AO3400A` `/OE` gate + 1A PTC + `SMF6.0A`) for 12V WS2815 or 5V WS2812B/SK6812 strips, plus 1× 4-channel analog 12V RGBW low-side PWM zone (`4× AO4406A`, 10A mini blade fused).
* **Wireless & OTA:** `ESP32-S3-WROOM-1-N16R8` with BLE 5, on-demand Wi-Fi SoftAP web UI, native USB-C (`USBLC6-2SC6` + `LM66200DRLR` ideal-diode OR-ing), and dual-partition rollback OTA.
* **Power & Battery Protection:** Dual `LMR36520ADDAR` 65V bucks (`3V3_SYS` & switched `5V_AUX`), `TPS7B8150-Q1` ultra-low-Iq `5V_CAN` LDO, `SMDJ24CA`/`SMBJ24CA` load-dump protection, `SS36C` reverse-battery protection, Camp Mode timeout, and 11.8V low-voltage cutoff.
* **Visual & Telemetry Diagnostics:** Clear-lid IP67 polycarbonate enclosure exposing 8× Green hardware-truth output ON LEDs, 8× Red fault LEDs, 8× Amber input LEDs, and 5× system status LEDs (`PWR`, `CAN`, `BLE`, `FLT`, `HB`), plus live per-channel Amps, `VBATT`, and power-stage NTC temperature.

---

## How to Build SwitchBot v1.0 Rev A

### Step 1 — Order the PCB & SMT Assembly

Grab the latest verified manufacturing bundle from `make release` (`dist/switchbot-v1.0-revA.zip`, built from `hardware/fab/`) or regenerate it locally (see [Building Fab Outputs Locally](#building-fab-outputs-locally)).

#### Option A: JLCPCB Economic PCBA *(Recommended)*
1. Upload **`hardware/fab/switchbot-revA-gerbers.zip`** with these PCB options:
   * **Layers / Thickness:** 4-layer FR-4, `1.6 mm`
   * **Stackup:** **`JLC04161H-7628`** (`1 oz` outer copper / `0.5 oz` inner copper)
   * **Finish / Mask:** Matte-Black soldermask (`150 × 100 mm`) — preserves exposed `B.Mask` high-current bus bars on the back
2. Enable **PCB Assembly → Economic PCBA → Top Side Only**, then upload:
   * BOM: **`hardware/fab/jlc-bom.csv`** (`56` lines, **`298` SMT parts**: `218` Basic + `80` Extended)
   * CPL: **`hardware/fab/jlc-cpl.csv`** (all `298/298` JLCPCB rotation offsets including `C1`, `U4`, `SW1`, and `SW2` are pre-calibrated)
3. **Volume Stock Note (`L1`, `L2`):** `C2046759` (Bourns `SRP6060FA-100M`) is fine for small prototype runs (2–15 boards). For larger batches (`25–100+` boards), substitute **`C79272`** (Sunlord `SWPA6045S100MT`, `6.0 × 6.0 × 4.5 mm`, `3.5 A` $I_{sat}$) directly in JLCPCB's BOM selector—it drops straight onto the existing `L1`/`L2` pads.
4. **Always inspect JLCPCB's 2D component placement preview** before checkout (especially `C1`, `U4`, `SW1/SW2`, diodes, and LEDs).

#### Option B: MacroFab (Turnkey / US Assembly)
* Upload **`hardware/fab/switchbot-revA-gerbers.zip`** and **`hardware/fab/switchbot-revA.XYRS`** (tab-delimited mils from bottom-left origin; `319` rows with the `298` SMT parts set to `Populate=1` and the `21` hand/THT parts set to `Populate=0`).

---

### Step 2 — Source & Hand-Solder the 21 Off-SMT Components

To keep JLCPCB assembly on the low-cost Economic tier and avoid THT assembly surcharges, **21 components per board** are sourced separately (DigiKey / Mouser / McMaster) and hand-soldered ([`docs/BOM.csv`](docs/BOM.csv)):

| Qty | RefDes | Part / Value | Manufacturer / MPN | Role / Notes |
|---:|---|---|---|---|
| `1` | `U1` | `ESP32-S3-WROOM-1-N16R8` | Espressif `ESP32-S3-WROOM-1-N16R8` | Main MCU (`N8` / `N16` / `N16R2` / `N16R8` drop-in compatible) |
| `2` | `U12, U13` | `BTS50015-1TAD` (`TO-263-7`) | Infineon `BTS500151TADXUMA1` | CH7–CH8 30A PROFETs (`BTS50025-1TAD` 25A drop-in alternate) |
| `1` | `J16` | `USB4085-GF-A` | GCT `USB4085-GF-A` | 16-pin THT USB-C receptacle (bench flash & serial) |
| `1` | `F3` | `Keystone 3568` + 10A Mini Blade Fuse | Keystone `3568` + Littelfuse `0297010.WXNV` | THT mini blade fuse holder & 10A fuse for 12V RGBW zone |
| `6` | `J3–J8` | 2-pos `5.08 mm` screw terminal | Phoenix / Degson `MKDS-3-2-5.08` | CH1–CH6 15A outputs (`Left = GND`, `Right = +12V OUT`) |
| `2` | `J9, J10` | 2-pos `7.62 mm` screw terminal | Phoenix Contact `MKDS 5/ 2-7,62 (1868076)` | CH7–CH8 30A outputs (`Left = GND`, `Right = +12V OUT`) |
| `1` | `J11` | 10-pos `3.81 mm` screw terminal | Phoenix / Degson `MKDS-1-10-3.81` | `IN1–8`, `IGN`, `G` |
| `3` | `J12–J14` | 3-pos `3.81 mm` screw terminal | Phoenix / Degson `MKDS-1-3-3.81` | `J12`: CAN (`H/L/G`), `J13–J14`: 5V Addr RGB (`5V/D/G`) |
| `1` | `J15` | 5-pos `5.08 mm` screw terminal | Phoenix / Degson `MKDS-1,5-5-5.08` | 12V RGBW zone (`12V / R / G / B / W`) |
| `1` | `JP1` | `2.54 mm` 1×2 male pin header | Generic `HDR-2.54-1x2` + jumper shunt | CAN 124Ω split termination (**leave OPEN** on vehicle tap) |
| `2` | `J1, J2` | M6 stud hardware (`6.4 mm` hole) | M6 brass / silicon-bronze bolt + Belleville washer + locknut | Main `+12V` and `GND` 100A battery studs |

---

### Step 3 — Enclosure, Main Fuse & Waterproof Harness

Built around an off-the-shelf IP67 polycarbonate box with zero rectangular CNC cutouts:

* **Enclosure:** **Hammond `1554VA2GYCL`** (`240 × 160 × 90 mm`, clear polycarbonate lid, IP67 EPDM gasket) + **`1554VAPL`** inner mounting panel + **`1554FT`** external mounting feet + `4× M3 × 12–15 mm` standoffs.
* **External Main Fuse *(REQUIRED)*:** Install a **waterproof 100A ANL or MIDI fuse holder + 100A fuse** within 18 inches of the vehicle battery `+` post using **`4–6 AWG`** primary cable and M6 heat-shrink ring lugs.
* **Sidewall Cable Glands & Deutsch Pigtails:**
  * Drill round holes in the sidewalls (`M20` for `J1`/`J2` & `CH7–8`; `M16` for `CH1–6` & `RGBW`; `M12` for `CAN` & `RGB1/2`) and terminate short external pigtails in sealed **Deutsch DT** (15A / RGB), **DTP** (30A), and **DTM** (inputs/CAN) connectors so any accessory or the entire PDM pulls cleanly in seconds.
  * **IP67 sealing rule:** Standard single-hole cable glands only seal on a **single round jacketed cable** (e.g., Ancor marine duplex or SJOOW). If passing loose TXL wires through one gland, use a **multi-hole silicone insert gland** so water cannot wick between wires.
* **Condensation Control:** Fit **`1× M12` IP68 ePTFE breather vent plug** (e.g., Gore / Amphenol) in a lower sidewall so engine-bay thermal cycling does not fog the clear lid.

---

### Step 4 — Vehicle CAN Tap (Jeep Wrangler JK)

* **CAN-IHS (`125 kbps`, zero wire cutting):** Build a **Radio `C2` 22-pin gray connector** pass-through T-harness behind the center bezel (`Pin 13 = CAN IHS+` White/Gray, `Pin 2 = CAN IHS-` White/Orange—always meter/verify pinout for your JK model year), or splice directly into the dash harness. *(Note: Jeep JK does **not** use a modular plug-in CAN star connector hub—those are 2018+ JL/JT only.)*
* **OBD-II Note:** An OBD-II pass-through Y-cable gives **`500 kbps` CAN-C** (RPM, speed, gear, ignition) only—exterior lights (high beams), doors, and EVIC messages live on **`125 kbps` CAN-IHS**.
* **Wiring:** Run a twisted `20–22 AWG` pair + `GND` through the firewall grommet to `J12` (`H / L / G`). Keep **`JP1` OPEN** when tapping an already-terminated vehicle bus.

---

### Step 5 — Assembly & Bring-Up Safety Checklist (Read Before Powering On!)

1. **⚠️ Insulate Under `J1`/`J2` M6 Hardware (`1554VAPL` Steel Panel):** `J1` (`+12V`) and `J2` (`GND`) are through-hole M6 studs. If using Hammond's galvanized steel `1554VAPL` inner panel, **you must maintain `≥ 12–15 mm` standoffs PLUS an insulating FR-4/polycarbonate/silicone sheet** underneath the PCB (and nylon caps/washers over the bottom bolt heads) so `+12V` can never short to the panel.
2. **Soldering `U12`/`U13` (`BTS50015-1TAD`) & `U1` (`ESP32-S3`):** `U12`/`U13` sit on large `100A` copper pours. Pre-warm the board on a **`130–150 °C` hot plate / preheater** alongside hot air (or use an 80W+ wide chisel tip) so thermal pads wet cleanly without lifting traces.
3. **Reinforce Exposed `B.Mask` Bus Bars (`> 40A` Continuous Loads):** Because Economic PCBA uses `1 oz` outer copper, flood the exposed `B.Mask` `+12V` horizontal strip and `CH7`/`CH8` drain bars on the bottom layer with solder—or solder a flattened **`10–12 AWG` bare copper wire** along the `+12V` bar if running `60–100A` continuous.
4. **3-Stage Bench Bring-Up Order:**
   1. **USB-C only (NO 12V connected):** Verify `PWR` LED, `+3V3` rail (`3.30V`), USB enumeration (`GPIO19/20`), and flash firmware.
   2. **Current-limited 12V bench supply (`0.5A` limit or `5A` inline fuse):** Verify `V_12V_LOGIC`, `5V_CAN` (`U4`), `3V3_SYS` (`U2`), switched `5V_AUX` (`U3`), and zero hot spots before ever connecting a car battery.
   3. **Vehicle CAN:** Boot firmware in **`TWAI_MODE_LISTEN_ONLY`** initially so bring-up code cannot disturb the Jeep bus.

---

## Building Fab Outputs Locally

```bash
make check-parts   # Live-verify all LCSC part numbers & stock against JLCPCB API
make fab           # Live partcheck + zone fill + ERC/DRC + Gerbers/drills + BOM/CPL/XYRS + PDFs + renders
make fab-offline   # Same pipeline skipping network LCSC lookup
make release       # Package verified outputs into dist/switchbot-v1.0-revA.zip
```

## Repository Layout

* [docs/SPECIFICATION.md](docs/SPECIFICATION.md) — Locked Rev A hardware & firmware architecture, pinout, and power budget
* [docs/BOM.csv](docs/BOM.csv) — Master `319`-component BOM (`298` JLCPCB SMT + `21` hand-solder/THT)
* [hardware/](hardware/README.md) — KiCad 9 schematic, 4-layer PCB layout, automation scripts, and fabrication outputs
* [firmware/](firmware/README.md) — ESP-IDF (C/C++) firmware (NimBLE, TWAI CAN, RMT/LEDC RGB, rule engine, OTA)
* [app/](app/README.md) — Companion mobile BLE app
* [LICENSE](LICENSE) — MIT License
