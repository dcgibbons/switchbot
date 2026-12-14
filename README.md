# SwitchBot v1.0 (Rev C)

**Open Source Smart Automotive Power Distribution Controller** using a slim **in-cab controller** (in a [custom 3D-printed ASA case](enclosure/README.md), `25.4 mm` height) wired cleanly to an under-hood IP66 **Bussmann `15303-2-2-4` RTMR** fuse/relay module (plus optional 2nd RTMR) for a **Jeep Wrangler JK** and general 12V vehicles.

Licensed under the [MIT License](LICENSE) · Open Source Hardware (`github.com/dcgibbons/switchbot`)

| Top (`99.0 × 96.0 mm`, 4-Layer) | Bottom (OSHW Attribution & Solid GND Reference) |
| :---: | :---: |
| ![SwitchBot v1.0 Rev C Top](hardware/docs/pcb_top.png) | ![SwitchBot v1.0 Rev C Bottom](hardware/docs/pcb_bottom.png) |

---

## Current Status

* **Hardware (Rev C PCB):** First prototype batch is currently **in production**; awaiting delivery for hand-assembly (`U1` + Molex Micro-Fit 3.0 headers) and bench bring-up testing.
* **Firmware:** Core control logic, Jeep JK CAN-IHS decoder, rules engine, power/camp-mode state machine, NVS config storage, and Web UI have been implemented and verified in the host Virtual Bench simulator (`firmware/`). On-target ESP32-S3 flashing and hardware validation will begin once the first Rev C boards arrive.
* **Enclosure:** Two-part support-free 3D-printed ASA case (`enclosure/`) is designed and ready for test-fitting with the assembled board.

---

## Capabilities & Hardware Summary

* **Split In-Cab + Under-Hood Architecture:** Keeps the microcontroller, CAN transceiver, input conditioning, USB-C, and status LEDs safely inside the cab (`custom 3D-printed ASA case`), while rugged sealed automotive relays and fuses stay under the hood inside a **Bussmann `15303-2-2-4` RTMR** (rated `-40 °C .. +125 °C`, IP66).
* **10× Unified Self-Protected Outputs (`OUT1–OUT10`):** `3×` `SN74AHCT125DR` (`U16–U18`, `5.00V` CMOS gate drive) → `10×` `NCV8402ASTT1G` (`42V / 2A` automotive SmartFETs with active drain clamp, overcurrent limit, thermal shutdown, and dedicated `F.Cu` drain thermal spreader zones; rated `≤ 0.5 A/ch` all 10 active continuously @ `+85 °C` cabin ambient / `1.0 A` single-ch intermittent) + Green hardware-truth gate ON LEDs (`LED33–LED42`), unified on a single **`J3` (`2×5`) `OUTPUT 1-10` dual-row select-gold locking Molex Micro-Fit 3.0 TPA** connector (`43045-1022`: Row B `1–5` = `OUT1–OUT5`, Row T `6–10` = `OUT6–OUT10`; Pin `1` marked on silkscreen). Drive up to 10 automotive relay coils (two 5-relay RTMR banks) as digital ON/OFF low-side switches.
* **8× Universal Tri-State Inputs + Ignition Wake (`J11` `2×6`):** `1kΩ 1206` series surge resistor + `SMAJ28CA` TVS + `100kΩ/100kΩ/100kΩ` divider + `BAV99` clamp to matched-die temperature-compensated Sziklai `Q13/Q14/Q15` `V_ADC_CLAMP` rail (`~2.81V`) → `CD74HC4051M96` ADC mux (`GPIO4`). All 8 inputs (`IN1–IN8`) are identical and auto-detect Open, GND (e.g., Alpine `KAC-001`), +5V, and +12V switches while awake; dedicated Ignition/ACC deep-sleep wake (`GPIO5`, `33kΩ/22kΩ` valid down to `~6.8V` cold crank).
* **Left-Edge Side-Emitting Status LEDs (`PWR`, `CAN`, `HB`):** `LED29` (`PWR`, Green `APA1606MGC`), `LED31` (`CAN`, Green `APA1606MGC`), and `LED32` (`HB`, Amber `APA1606SYCK`) with `330 Ω` current-limit resistors are right-angle side-emitting SMD LEDs along the **left PCB edge (`x = 1.35 mm`, `y = 58.0 / 64.0 / 70.0 mm` below USB-C `J16`)** so case cover slots show status from the outside. Powered via `Q11` (`AO3401A`, `BIAS_EN_N` `GPIO7`) so they shut off cleanly in deep sleep.
* **Hardened Automotive Power & Sleep Cutoff (`V_3V3_BIAS`):** External `5A` fuse → **`SM8S28CA` (`D1`, `6.6 kW` DO-218AB ISO 16750-2 400 ms load-dump TVS)** → **`BSMD2920-150-60V` (`F1`, `1.5A` @ 25 °C / `0.74A` @ 85 °C resettable PTC)** → **`B360A-13-F` (`D31`, `60V 3A` SMA Schottky for `6V` cold-crank headroom)** + `100% X7R/C0G` ceramics (`zero electrolytic/X5R`) → `LMR36520ADDAR` (`5.00V`) → dual `SS34` OR-ing → `TLV62569DBVR` (`3.33V`). High-side P-FET `Q11` (`AO3401A`, `BIAS_EN_N` `GPIO7`) removes static bias current from status LEDs and `Q12` (`SS8050` `RGB_OE_N`) in deep sleep.
* **Native Jeep JK ISO 11898-3 CAN-IHS (`125 kbps`):** NXP **`TJA1055T/3/1J`** (`U14`, `3.3V` open-drain `RXD` pulled up via `5.1kΩ` `R121` to `+3V3` → `RTC_GPIO3` deep-sleep wake, `BAT` & `WAKE` on `V_12V_LOGIC`) + **`PESD2CAN,215` (`D15`, ±30 kV ESD protection)** + `ACT45B-510` common-mode choke + dual `100pF/50V C0G` EMI caps (`5.1kΩ` `RTH/RTL` termination built in — no jumper needed) on `J12` (`2×2`).
* **2× Short-Proof 5V Addressable RGB + USB-C + BLE/Wi-Fi:** `ESP32-S3-WROOM-1-N8` (`-40..+85 °C` industrial temp grade — do **not** substitute `+65 °C`-rated `N16R8`), SMD USB-C (`TYPE-C-31-M-12` + `USBLC6-2SC6`), and `J13` (`2×3`) dual short-proof 5V RGB data (`300Ω + 100Ω 1206` [`400Ω`] → **`4× US1M` (`D70–D73`) into a `4.60 V` `CJ431` (`U20`) + `BCP53-16` (`Q16`) active power shunt + `SMBJ6.0A` (`D12`) ESD TVS** → `50mA 60V` resettable PTC `F2/F3`, survives continuous `+16V` / `24V` short-to-battery with zero `V_5V_SYS` back-feed and unclipped `5.00V` HIGH). All 5 headers (`2×1`, `2×2`, `2×3`, `2×5`, `2×6`) have unique pin counts for foolproof keying, with Pin `1` (board-edge square-pad row) marked cleanly beside the Pin `1` row on `F.SilkS` and next to the square pad on `B.SilkS`.

---

## How to Build SwitchBot v1.0 Rev C

### Step 1 — Order the PCB & SMT Assembly

Grab the verified manufacturing bundle from `make release` (`dist/switchbot-v1.0-revC.zip`, built from `hardware/fab/`) or regenerate it locally (see [Building Fab Outputs Locally](#building-fab-outputs-locally)).

#### Option A: JLCPCB Economic PCBA *(Recommended — Single Build Path)*
1. Upload **`hardware/fab/switchbot-revC-gerbers.zip`** with these PCB options:
   * **Layers / Thickness:** 4-layer FR-4, `1.6 mm` (`99.0 × 96.0 mm` — qualifies for `< 100 × 100 mm` pricing)
   * **Stackup:** **`JLC04161H-7628`** (`1 oz` outer copper / `0.5 oz` inner copper)
   * **Surface Finish / Mask:** HASL (or ENIG) + **Green soldermask** (`J16` `0.200 mm` pad clearance requires standard Green)
   * Enable **PCB Assembly → Economic PCBA → Top Side Only** (keep JLCPCB's default **`5 mm` SMT process edge rails** enabled since `J16` and `LED29/31/32` sit near the left edge), then upload:
     * BOM: **`hardware/fab/jlc-bom.csv`** (**`225` SMT parts**: `172` Basic across `30` lines + `53` Extended across `22` lines = `52` BOM lines)
     * CPL: **`hardware/fab/jlc-cpl.csv`**
2. **Always inspect JLCPCB's 2D/3D component placement preview before checkout** — confirm Pin 1 / cathode / lens orientation on every polarized or side-emitting part (especially **`LED29/LED31` (`C5879014`) & `LED32` (`C5878913`)**, whose lenses must point **LEFT toward `x = 0.0 mm`** with the cathode `F.SilkS` L-bracket pad **downward/`+Y`**, **`D1` (`SM8S28CA`, `C2886273`)**, **`D31` (`B360A-13-F`)**, **`D12` (`SMBJ6.0A`, `C113976`)**, **`Q16` (`BCP53-16`)**, **`U20` (`CJ431`)**, `D14` (`C2827654`), `D15` (`PESD2CAN,215`), `D70–D73` (`US1M`), `J16` (`C165948`), `Q1–Q10` (`NCV8402ASTT1G`), `U3` (`C141836`), `U14` (`TJA1055T/3/1J`), `SW1/SW2` (`C318884`), and diodes/LEDs).

#### Option B: MacroFab (Turnkey / US Assembly)
* Upload **`hardware/fab/switchbot-revC-gerbers.zip`** and **`hardware/fab/switchbot-revC.XYRS`** (tab-delimited mils from bottom-left origin; `231` component rows: `225 Populate=1, 6 Populate=0`).

---

### Step 2 — Source & Hand-Solder the 6 Off-SMT Components + TPA Harnesses

Only **6 components per board** are hand-soldered ([`docs/BOM.csv`](docs/BOM.csv)), and ready-to-paste Mouser BOMs (using select-gold Molex Micro-Fit 3.0 dual-row headers, TPA plug housings + lock clips, and `43030-0008` 24–20 AWG terminals) are generated locally into `hardware/fab/mouser-1board.csv` and `hardware/fab/mouser-2boards.csv` via `make fab` / `make release` (Pin `1` is always the board-edge square-pad row, marked `"1"` beside Pin 1 on `F.SilkS` and next to the square pad on `B.SilkS`):

> **Hand-Solder Assembly Order (`U1` first, headers second, `J16` shell reinforcement):**
> 1. **Solder `U1` (`ESP32-S3-WROOM-1-N8`) first while the PCB lies flat:** Tack two opposite corner castellated pads flush to the board, solder the remaining perimeter castellated pads, then **preheat the PCB to `120–140 °C`** before flipping the flat board upside-down and flowing solder into the **`2.5 mm` `B.Cu` pad 41 hole** using a wide chisel tip (solid multi-layer GND plane sinks heat rapidly).
> 2. **Reinforce `J16` USB-C shield legs:** Manually reflow/add solder fillets to `J16`'s THT mechanical shell legs (`S1`) on `B.Cu` for cable insertion strength.
> 3. **Install the five `9.9 mm`-tall Micro-Fit 3.0 headers (`J1, J3, J11, J12, J13`) afterward:** Seat each right-angle header flush against the board edge, tack one `MP` mounting lug from the bottom, check seating, then solder the signal pins and remaining `MP` lug.

| Qty | RefDes | Part / Value | Manufacturer / MPN | Mouser PN | Pinout & Role (Pin 1 Marked on PCB) |
|---:|---|---|---|---|---|
| `1` | `U1` | `ESP32-S3-WROOM-1-N8R2` | Espressif `ESP32-S3-WROOM-1-N8R2` | `356-ESP32-S3WRM1N8R2` | Main MCU (`-40..+85 °C`; `-N8` / `-N16` pin-compatible alternates; do **not** use `+65 °C` `R8` variants) |
| `1` | `J1` | `2×1` R/A Micro-Fit 3.0 header | Molex `43045-0222` + `43025-0200` | `538-43045-0222` / `538-43025-0200` | `PWR` (`Pin 1 = +12V`, `Pin 2 = GND`) |
| `1` | `J3` | `2×5` R/A Micro-Fit 3.0 header | Molex `43045-1022` + `172952-1001` + `2× 172953-1001` | `538-43045-1022` / `538-172952-1001` / `538-172953-1001` | `OUTPUT 1-10` (`Pins 1–5 = OUT1–OUT5`, `Pins 6–10 = OUT6–OUT10`) |
| `1` | `J11` | `2×6` R/A Micro-Fit 3.0 header | Molex `43045-1222` + `172952-1201` + `2× 172953-1201` | `538-43045-1222` / `538-172952-1201` / `538-172953-1201` | `INPUTS` (`Pins 1–8 = IN1–IN8`, `Pin 9 = IGN`, `Pins 10–12 = GND`) |
| `1` | `J12` | `2×2` R/A Micro-Fit 3.0 header | Molex `43045-0423` + `172952-0401` + `2× 172953-0401` | `538-43045-0423` / `538-172952-0401` / `538-172953-0401` | `CAN-IHS` (`Pin 1 = CANH`, `Pin 2 = CANL`, `Pins 3–4 = GND`) |
| `1` | `J13` | `2×3` R/A Micro-Fit 3.0 header | Molex `43045-0622` + `172952-0601` + `2× 172953-0601` | `538-43045-0622` / `538-172952-0601` / `538-172953-0601` | `5V RGB` (`Pin 1 = D1`, `Pin 3 = D2`, `Pins 2, 4–6 = GND`) |
| `40` | *(crimp)* | Micro-Fit 3.0 select-gold crimp (24–20 AWG) | Molex `43030-0008` | `538-43030-0008` | `34` pins used across `J1/J3/J11/J12/J13` + `6` spares |

---

### Step 3 — Under-Hood Bussmann `15303-2-2-4` RTMR & In-Cab Installation

* **In-Cab Controller (Custom 3D-Printed ASA Case):** Mount the `99.0 × 96.0 mm` PCB horizontally under the dash (plus an overhead cab drip shield) on its symmetric **`90.0 × 87.0 mm`** M3 standoffs (`4.5 mm` corner insets at `(4.5, 4.5)`, `(94.5, 4.5)`, `(4.5, 91.5)`, `(94.5, 91.5)`). Include **screened bottom vent slots** (and enable a firmware Wi-Fi AP idle timeout) to keep internal self-heating below the `ESP32-S3-WROOM-1-N8` `+85 °C` ceiling in summer cabin heat. All 5 dual-row Micro-Fit 3.0 harnesses plug horizontally into the top (`J3`) and bottom (`J1, J11, J12, J13`) edges; add a **zip-tie strain-relief post behind `J1`** (`43025-0200` has no TPA clip). USB-C (`J16` at `y = 48.0 mm`) and the 3 right-angle side-emitting status LEDs (`PWR`, `CAN`, `HB` at `x = 1.35 mm`, `y = 58.0 / 64.0 / 70.0 mm`) align with cutouts along the left wall, and the ESP32-S3 antenna sits flush at the right edge (`x = 99.0 mm`). `SW1` (`BOOT`) and `SW2` (`RESET`) sit top-accessible under optional case pinholes.
* **Under-Hood Relay/Fuse Box (`Bussmann 15303-2-2-4` RTMR):** Mount in engine bay with Delphi Metri-Pack 280 sealed terminals/seals. Wire relay coil `+86` (or `85`) feeds to fused ignition/battery power inside the RTMR, and run a 10-conductor **`20 AWG`** loom (`43030-0008` terminals) straight through the firewall grommet to `J3` (`OUT1–OUT10`; or add an inline sealed Deutsch `DT04-12PA`/`DT06-12SA` quick-disconnect in the engine bay if split-harness servicing is desired).
  * **Reverse-Battery Behavior Note:** `D31` (`B360A-13-F`, `-60V`) protects SwitchBot logic rails cleanly up to `-60V`, whereas external RTMR relay coils can conduct reverse current through `NCV8402` SmartFET body diodes if vehicle battery polarity is reversed — use **unsuppressed or resistor-suppressed relay coils ONLY** (never diode-shunted relays).
* **Controller Power Feed (`J1`):** Tap a **mandatory external `5A` automotive blade-fused** cab battery feed (board adds `SM8S28CA` load-dump TVS `D1` → `1.5A 60V` resettable PTC `F1` → `B360A-13-F` reverse-polarity Schottky `D31`) and solid chassis `GND` using **`20 AWG`** wire (`43030-0008`).
* **Environmental Sealing (Cab Moisture Protection):** After full bench verification, apply **silicone conformal coating** (e.g., MG Chemicals `422C`) while carefully masking the Micro-Fit 3.0 header pins/latches, USB-C receptacle (`J16`), and tactile buttons (`SW1/SW2`), and fit a **silicone USB-C dust plug** into `J16` before in-cab installation.

---

### Step 4 — Vehicle CAN-IHS Tap (Jeep Wrangler JK)

* **CAN-IHS (`125 kbps`, zero wire cutting):** Build a **Radio `C2` 22-pin gray connector** pass-through T-harness behind the center bezel (`Pin 13 = CAN IHS+` White/Gray, `Pin 2 = CAN IHS-` White/Orange — always meter/verify pinout for your JK model year), or splice directly into the interior CAN-IHS dash pair. *(Note: Jeep JK uses `125 kbps` fault-tolerant ISO 11898-3 CAN-IHS for body/lights/EVIC — the `TJA1055T/3/1J` transceiver natively supports CAN-IHS with `5.1kΩ` `RTH/RTL`, `PESD2CAN` ESD protection, and no external termination jumper.)*
* **Wiring:** Connect twisted `20–22 AWG` pair + `GND` to `J12` (`Pin 1 = CANH`, `Pin 2 = CANL`, `Pins 3–4 = GND`).

---

### Step 5 — Assembly & Bench Bring-Up Checklist

1. **USB-C only (NO 12V connected):** Verify `3.33V` `+3V3` (`U3`), `PWR` LED (`LED29` when `BIAS_EN_N` low), USB enumeration (`GPIO19/20`), and flash firmware.
2. **Current-limited 12V bench supply (`0.5A` limit):** Verify `V_12V_LOGIC`, `V_5V_SYS` (`5.00V` `U2`), `V_5V_OR` (`SS34`), `+3V3` (`3.33V` `U3`), `V_3V3_BIAS` (`Q11`), `OUT1–OUT10` low-side sinking, `IN1–IN8` ADC detection, and `IGN_SENSE` (`GPIO5`) wake before connecting to vehicle power.
3. **Vehicle CAN (`PWON` Latch Note):** Boot firmware in **`TWAI_MODE_LISTEN_ONLY`** initially so bring-up code cannot disturb the Jeep bus, and **pulse `CAN_EN` (`GPIO41`) HIGH once during initialization before entering deep sleep** to clear `TJA1055T/3/1J`'s power-on `PWON` latch on open-drain `RXD`.

---

## Building Fab Outputs Locally

```bash
make check-parts   # Live-verify all LCSC part numbers & stock against JLCPCB API
make fab           # Live partcheck + zone fill + ERC/DRC + Gerbers/drills + BOM/CPL/XYRS + PDFs + renders
make fab-offline   # Same pipeline skipping network LCSC check
make release       # Package verified outputs into dist/switchbot-v1.0-revC.zip
```

## Repository Layout

* [docs/SPECIFICATION.md](docs/SPECIFICATION.md) — Rev C hardware & firmware architecture, GPIO map, and electrical spec
* [docs/BOM.csv](docs/BOM.csv) — Master `231`-component BOM (`225` JLCPCB SMT + `6` hand-solder/THT, `58` grouped lines)
* [hardware/](hardware/README.md) — KiCad 9 schematic, 4-layer PCB layout, automation scripts, and fabrication outputs
* [enclosure/](enclosure/README.md) — Parametric OpenSCAD two-part support-free ASA enclosure, STLs, and renders
* [firmware/](firmware/README.md) — ESP-IDF (C) firmware & Virtual Bench simulator (NimBLE, SoftAP Web UI, TWAI CAN, RMT WS2812B, rule engine, OTA)
* [app/](app/README.md) — Companion mobile BLE app
* [LICENSE](LICENSE) — MIT License
