# SwitchBot v1.0 Rev B Roadmap — Cost Reduction, Engineering Fixes & Competitive Positioning

> **Status:** Planning baseline created after locking and ordering SwitchBot v1.0 Rev A (`58312bf` / tag `v1.0-revA`). Validate Rev A bench/vehicle metrics first before spinning Rev B.

---

## 1. Rev A Baseline Cost & BOM Audit

Audited directly against `hardware/docs/bom.csv`, `hardware/fab/jlc-bom.csv`, `hardware/scripts/parts_catalog.py`, `hardware/scripts/build_fab.py`, `docs/SPECIFICATION.md`, and `README.md`.

### Rev A Component & Line Counts
| Category | Unique BOM Lines | Total Parts / Board | Notes |
|---|---:|---:|---|
| **JLCPCB Basic SMT** | **30** | **218** | `$0` feeder fee (`0603`/`0805`/`1206` passives, `29×` `0805` LEDs, `8× 1N4148WS`, `AO3400A`, `U25` `LM393`) |
| **JLCPCB Extended SMT** | **26** | **80** | `26 × $3.00 = $78.00` feeder fee/order (`$105.30` w/ 35% tariff) |
| **Subtotal JLCPCB SMT (`jlc-bom.csv`)** | **56** | **298** | Top-side Economic PCBA, `150 × 100 mm`, 4-layer `1 oz / 0.5 oz` |
| **`HAND_GLOBAL` (SMD Hand-Solder)** | **2** | **3** | `U1` (`ESP32-S3-WROOM-1-N16R8`) + `U12, U13` (`2× BTS50015-1TAD`, MPN `BTS500151TADATMA2`) |
| **`DNP_HAND` (THT / Mechanical)** | **18** | **18** | `F3` (`Keystone 3568` + fuse), `J1–J2` (M6 studs), `J3–J15` (13× screw terminals), `J16` (`USB4085-GF-A`), `JP1` |
| **Total Board BOM (`docs/bom.csv`)** | **76** | **319** | Plus off-board enclosure (`1554VA2GYCL` + `1554VAPL` + `1554FT` + glands/vent) & external 100A MIDI/ANL fuse |

### Rev A Landed Unit Cost Breakdown (USD / Unit, incl. 35% U.S. China Tariff on JLCPCB)
| Cost Bucket | Qty 5 | Qty 50 | Qty 100 | % of Materials (Qty 100) |
|---|---:|---:|---:|---:|
| 4-Layer PCB (`150×100 mm`) | `$6.00` | `$2.10` | `$1.75` | 1.4% |
| JLCPCB Economic PCBA Setup (`$9.50`) + `26` Ext. Fees (`$78`) + Placement (`$0.51`) | `$18.01` | `$2.26` | `$1.39` | 1.1% |
| JLCPCB SMT Parts (`298` pcs) | `$24.97` | `$18.41` | `$16.26` | 13.4% |
| **35% U.S. China Tariff + DHL Shipping** on JLCPCB order | `$22.14` | `$9.47` | `$7.99` | 6.6% |
| **Subtotal — JLCPCB Landed PCBA** | **`$71.12`** | **`$32.24`** | **`$27.38`** | **22.6%** |
| Off-SMT Hand-Solder Electronics (`U1`, `2× BTS50015`, 13× Phoenix TBs, `J16` USB-C, `F3`, M6 studs) | `$52.80` | `$41.35` | `$36.52` | **30.1%** |
| Enclosure & Mechanical (`1554VA2GYCL` + `1554VAPL` + `1554FT` + standoffs/insulator + glands/vent) | `$80.50` | `$65.00` | `$57.30` | **47.3%** |
| **Total Materials** *(excl. external 100A fuse & Deutsch pigtails)* | **`$204.42`** | **`$138.59`** | **`$121.20`** | **100%** |
| Skilled Bench Assembly Labor *(if commercial; DIY = `$0`)* | `$35.00` | `$25.00` | `$20.00` | — |
| **All-In Commercial Build Cost** | **`$239.42`** | **`$163.59`** | **`$141.20`** | — |

> **Key Takeaway:** At Qty 50–100, **77% of material cost** sits in the Hammond enclosure/steel panel/feet (`$57–$65`) and 21 off-SMT DigiKey/Mouser parts (`$37–$41`), while the entire 298-part 4-layer JLCPCB PCBA (including 35% tariff) is only `$27–$32`.

---

## 2. Known Rev A Items to Fold into Rev B

### Engineering & Reliability Fixes Already Identified
1. **`U25` Deep-Sleep Draw (`~0.5 mA` → `~81 µA`):** Standard bipolar `LM393` draws `~400–450 µA` + `77 µA` in `R132/R133` (`33k/10k`) ≈ `~0.5 mA` (harmless on a 70Ah Jeep JK battery, but exceeds the `<0.25 mA` spec). Swap `U25` for a micropower comparator (`MCP6541` `0.6 µA` or `TLV3691` `75 nA`) + `1MΩ/330kΩ` divider (`2.5 µA`). *(Do not replace `U25` with a P-FET — open inputs float to `1.65V` via the `22k/22k` bias and pull `WAKE_DIODE_OR` to `~2.2V`.)*
2. **`L1/L2` Qty 100 Stockout Fix:** Replace `SRP6060FA-100M` (`C2046759`, `~$0.85` ea, stock shortfall at Qty 100) with `SWPA6045S100MT` (`C79272`, `~$0.08` ea, `100k+` stock, same footprint).
3. **`D27–D30` Wake Diode Voltage Rating Upgrade (`30V` → `100V`):** Replace `BAT54A` (`30V` `VRRM`, Extended `C181199`) with `1N4148WS` (`75–100V` `VRRM`, Basic `C2128` already on board) for clean margin under `38.9V` clamped load dumps.
4. **Input & `IS` Clamp Leakage Fix (`BAT54S` → `BAV99` Basic):** Delete redundant `D17, D18` on `MUX1_COM`/`MUX2_COM` and replace `BAT54S` (`C7420333`) with `BAV99` (`C2500`, Basic) for `~100×` lower high-temp leakage at `105°C` engine-bay soak.
5. **Eliminate Steel-Panel Short Risk (`1554VAPL`):** Moving to `≤100 × 100 mm` lets the PCB mount directly onto molded polycarbonate bosses inside a `1554H2GYCL` (or flanged IP67 PC box), removing the galvanized steel inner plate under the `+12V` M6 stud.

### Rev A Bench & Jeep Validation Checklist (Verify Before Freezing Rev B)
- [ ] Closed-box thermal rise (`1554VA2GYCL`) at `40–60A` sustained load across `BTS7004` / `BTS50015` & `1 oz` + bus-bar `B.Mask` reinforcement
- [ ] Real-world Jeep JK `125 kbps` CAN-IHS `TWAI_MODE_LISTEN_ONLY` decode, WUP sleep wake, and bus-idle deep sleep transition
- [ ] Universal input `ADC1` thresholds across Open / GND (`Alpine KAC-001`) / `+5V` / `+12V` + `LM393` comparator wake under ignition/crank droop
- [ ] Internal wire bend radius inside enclosure (`4–6 AWG` primary, `10–12 AWG` CH7–8, `14–16 AWG` CH1–6) before finalizing smaller box height

---

## 3. Top 10 Quantified Rev B Cost Cuts (incl. 35% U.S. China Tariff)

| # | Rev B Change | What It Replaces | Functional / Risk Tradeoff | Est. Savings @ Qty 5 | Est. Savings @ Qty 50–100 |
|---:|---|---|---|---:|---:|
| **1** | **Downsize box to `Hammond 1554H2GYCL` (`180×120×60`, `$21`) at Q5 or flanged IP67 PC box (`$13`) at Q50–100; mount PCB directly to molded plastic bosses** | `1554VA2GYCL` + steel `1554VAPL` + `1554FT` + insulator (`$66.50` / `$49–$56`) | Tighter wire bend radius; **safety upgrade** (eliminates steel-panel short hazard under M6 studs). Requires `≤100×100 mm` PCB. | **`$37.50`** | **`$37.30–$41.50`** |
| **2** | **Switch to Degson UL/IEC screw terminals (`DG129-5.08`, `DG636-7.62`, `DG128-3.81`) from LCSC** | 13× Phoenix Contact DigiKey blocks (`MKDS-3/5/1`, `$29.08` / `$20–$23`) | None — UL/IEC rated, same PCB footprints (already noted as alternates in `parts_catalog.py`). | **`$23.00`** | **`$16.50–$18.20`** |
| **3** | **Single `65V→5V` `LMR36520` (`SWPA6045S100MT` `C79272`) → `5V_SYS` + `AO3401A` P-FET (`5V_AUX`) + `2× SS14` OR-ing + `SY8089AAAC` (`55 µA`) `3.3V` sync buck** | `U3` (2nd `LMR36520`), `2× SRP6060FA`, `U4` (`TPS7B8150`), `U5` (`AP2112K`), `U26` (`LM66200`) | None — fixes `L1/L2` Qty 100 stockout; `~81 µA` total sleep Iq (w/ micropower `U25`) beats `<0.25 mA` budget by `3×`. | **`$7.70`** | **`$4.60–$5.10`** |
| **4** | **Consolidate 7 Extended BOM lines into Basic/shared parts:** `D2→SMDJ`, `D12/13→2nd USBLC6`, `F2→F1`, `BAT54A→1N4148WS` (Basic), `BAT54S→BAV99` (Basic), `SW→TS-1187A` (Basic), delete `D17/18` & `D32–35` | 7 Extended feeder fees (`$28.35/order` w/ tariff) + 28 parts | Zero functional loss; **upgrades** `F2` to `33V`, wake diodes to `100V`, and cuts 105°C ADC leakage `100×`. RGBW strips are resistive (do not need 4× SMC `SS36C`). | **`$7.50`** | **`$1.75–$2.15`** |
| **5** | **Shrink 4-layer PCB to `≤ 100 × 100 mm`** | `150 × 100 mm` 4-layer PCB | Tighter layout (unlocked by Cuts #3, #4, #7, #8, #9 + consolidating `6× 2-pos` → `2× 6-pos` terminals). Hits JLCPCB's `$7` 4-layer price cliff. | **`$6.20`** | **`$1.50–$1.75`** |
| **6** | **Swap `CH7–CH8` to drop-in `BTS50025-1TAD` (`BTS500251TADATMA2`, 25A nominal)** | `2× BTS50015-1TAD` (33A nominal, `$12.32` / `$8.40–$9.60`) | Max continuous CH7–8 drops `30A → 25A` (still handles 300W light bars & ARB twin compressors). | **`$5.00`** | **`$3.50–$4.00`** |
| **7** | **Swap `CH3–CH6` (`4× BTS7004-1EPP`) → `2× BTS7008-2EPA` (`C534830` dual PROFET)** | `4× BTS7004-1EPP` (15A each) | CH3–CH6 drop `15A → 7.5A` nominal (`10A` peak); CH1–2 stay 15A, CH7–8 stay 25A. *(Do not use 50 mΩ ST `VND7050AJ` — too weak.)* | **`$4.55`** | **`$3.35–$3.65`** |
| **8** | **Feed 12V RGBW `+12V` from CH6 eFuse + drive 3.3V logic-level FETs (`AO3400A` / dual low-Vth SO-8) directly from ESP32 PWM; combine `U19–U20` into `1×` dual/quad buffer** | `F3` (`Keystone 3568` + 10A fuse) + `U21–U24` (`4× SN74AHCT1G125`) + `4× AO4406A` + 8 passives | Uses CH6 (or internal PROFET) as resettable eFuse with live amp telemetry (no opening IP67 box for blown fuses); `AO3400A` caps `2.5A/ch` (`10A` total). | **`$3.20`** | **`$2.05–$2.35`** |
| **9** | **Replace `2× TCA9555PWR` (Extended, 9 NC pins) → `3× SN74HC595DR` (`C5947` Basic)** | `U17, U18` I2C expanders | Uses 3 GPIOs (`GPIO8/9/43`) instead of I2C; `/OE` pull-up preserves High-Z boot failsafes. Keeps all 29 diagnostic LEDs. | **`$2.60`** | **`$1.35–$1.50`** |
| **10** | **Downgrade `U1` to `ESP32-S3-WROOM-1-N8` (`C2913198`) + SMD USB-C (`C165948`)** | `ESP32-S3-WROOM-1-N16R8` + THT `USB4085-GF-A` | 8MB Flash / 512KB SRAM (no 8MB Octal PSRAM — unneeded for BLE/TWAI CAN/RMT/SoftAP); SMD USB-C is fine inside sealed box for bench flashing. | **`$2.90`** | **`$2.75–$3.05`** |
| **+Scale** | **Turnkey Scale (Qty 50–100 only): JLCPCB Standard PCBA (`U1` + consigned `U12/U13`) + `2 oz` outer copper** | Hand preheat reflow of `U1/U12/U13` + manual `B.Mask` copper bus-bar soldering | Adds `~$1.75–$2.50/bd` PCB/setup cost, eliminates **`$15–$19/bd`** skilled bench labor & thermal-pad rework defects. | *(Skip @ Q5)* | **`+$13–$16.50` net** |

---

## 4. Three-Tier Rev B Roadmap

| Tier | Scope of Changes | Qty 5 (Materials) | Qty 50 (Materials) | Qty 100 (Materials) | Qty 100 (All-In w/ Labor) |
|---|---|---:|---:|---:|---:|
| **Rev A Baseline** | `150×100 mm`, 26 Ext. lines, Phoenix TBs, `1554VA2GYCL`+panel+feet | **`$204.42`** | **`$138.59`** | **`$121.20`** | **`$141.20`** |
| **Tier 1: "Free Money"** *(Zero Feature Loss)* | Cuts **#2, #3, #4, #9, #10** + micropower `U25`. Keeps `150×100 mm`, all 29 LEDs, all 6×15A + 2×30A PROFETs, `1554VA2GYCL`. | **`$161.50`** *(-21%)* | **`$109.25`** *(-21%)* | **`$95.04`** *(-22%)* | **`$112.04`** *(-21%)* |
| **Tier 2: "Smart Simplification"** | Tier 1 + Cuts **#1, #5, #6, #7, #8** (`≤100×100 mm` PCB, `1554H2GYCL` direct plastic-boss mount, `2× BTS7008-2EPA`, `BTS50025`, RGBW eFuse + direct 3.3V FETs). | **`$105.05`** ***(-49%)*** | **`$66.00`** ***(-52%)*** | **`$56.34`** ***(-54%)*** | **`$73.34`** *(-48%)* |
| **Tier 3: "Turnkey Commercial"** *(Qty 50–100 Scale)* | Tier 2 + Flanged IP67 PC box (no `1554FT`), **JLCPCB Standard PCBA** (zero SMD hand-soldering), **`2 oz` outer copper** (zero manual bus-bar tinning), consolidated output blocks. | *(Use Tier 2 @ Q5)* | **`$58.48`** *(All-in `$64.48`, -61%)* | **`$49.08`** *(-60%)* | **`$54.08`** ***(-62%)*** |

---

## 5. Automotive Safety Non-Negotiables (What NOT to Cut)

Do **not** remove or downgrade these 7 items in any Rev B tier:
1. **`D1` (`SMDJ24CA` 3 kW bidirectional TVS across M6 studs):** Required for ISO 16750-2 load-dump clamping and 24V jump-start survival (`Vrwm = 24V`).
2. **`D31` & `D38` (`SS36C` 60V reverse-polarity diodes) + `R50` (`150Ω` `ReverSave`) + `F1` (`1812L110/33MR` 33V PTC):** `D1` clamps ISO 7637-2 Pulse 1 to `-38.9V`, which exceeds a 40V `SS34`/`SS14` diode rating — keep **60V** `SS36` parts.
3. **`65V` Primary Automotive Buck Rating (`LMR36520ADDAR`):** Never swap `U2` for an 18–28V consumer buck directly on `V_12V_LOGIC` (clamped load dumps hit `~39V`).
4. **Automotive CAN Front-End (`U14` `TCAN1044VDRQ1` + `L3` `ACT45B-510` AEC-Q200 CMC + `D15` `PESD2CAN` + `CAN_STB` pull-up):** Provides ±58V bus fault protection, WUP sleep wake, and silent boot so an MCU crash cannot disrupt the Jeep's CAN-IHS bus.
5. **True `< 0.25 mA` Deep-Sleep Budget:** Keep CAN WUP, `5V_AUX` disconnect, `PROFET_DEN` shutdown, micropower wake comparator (`MCP6541`/`TLV3691`), and `SY8089AAAC` (`55 µA` PFM).
6. **Input Surge Protection (`D3–D11` `SMAJ24CA` + `33kΩ`/`47kΩ` series isolation):** Cheap (`~$0.35/bd`) protection against ±15kV ESD and inductive transients on cabin/engine-bay leads.
7. **External 100A ANL/MIDI Main Battery Fuse + M6 Primary Studs + IP68/IP69K ePTFE Breather Vent.**

---

## 6. 2025–2026 Competitive Positioning Summary

| Product | Category | Street Price | Channels / Max | Solid-State? | Hardwired Inputs | Native Vehicle CAN | RGB / RGBW Built-in | App / UI / Ecosystem | Open? |
|---|---|---|---|---|---|---|---|---|---|
| **SwitchBot v1.0** | Open Off-Road Smart PDM | `~$394` JLC (5u) + `~$164` Mouser (1u); **Tier 2/3 `$54–$105`** | **8 ch** (100A) | Yes (PROFET + `IS`) | **8 universal 4-state** (KAC-001) + IGN | **Yes** (`25k–1M`, JK CAN-IHS + WUP) | **Yes** (`2×` 5V Addr + 10A 12V RGBW) | BLE 5 + Wi-Fi Web UI + OTA | **MIT Open** |
| **Auxbeam AR-800 / AC-1200** | Budget Panel | `$250–$340` | 8–12 ch (`60–100A`) | Yes | `0` (+IGN) | No | No *(button backlight)* | Physical panel + BLE | No |
| **Voswitch JK100 / JL400** | Serviceable Panel | `$200–$279` | 4–8 ch (`80–100A`) | No (relays/fuses) | `0` (+IGN) | No | No *(button backlight)* | OEM-fit dash panel | No |
| **Garmin PowerSwitch** | CarPlay / Tread Hub | `~$500` | 6 ch (`100A`) | Yes (IPX7) | `2` | No | No | CarPlay / Android Auto / Tread | No |
| **sPOD SourceLT / BantamX** | Premium PDM | `$428–$1,000+` | 6–8 ch (`100A`) | Yes | `6` (jumper) + 2 | No *(needs ~$120 CANM8)* | No | BLE + HD / Touchscreen | No |
| **Switch-Pros SP-9100 / RCR-12** | Premium PDM | `$659–$1,100` | 8–17 ch (`125–150A`) | Yes (IP67) | `2–3` + IGN | No *(RS-485)* | No | Sealed keypad + BLE | No |
| **REDARC RedVision TVMS** | Overland / Canopy | `$780–$1,329+` | 10 ch (`40–80A`) | Rogue: Yes | `8` + tank/temp | `R-Bus` only (not OEM) | No | 4.3" Display + BLE | No |
| **Hardwire / Link / Haltech / ECUMaster / AiM** | Motorsport CAN PDMs | `$850–$1,800+` | 8–32 ch (`100–200A`) | Yes (IP65/67) | `6–16` A/D | **Yes** (DBC / ECU CAN) | No | PC tool + CAN dongle | Closed |
| **BMPRO JHub / EmpirBus / CZone** | RV / Marine Switching | `$825–$3,500+` | Modular | Mixed/Yes | RV/Marine modules | `RV-C` / `NMEA 2000` | No | Tablet / MFD displays | No |
| **dingoPDM / TrailCurrent** | Open-Source PDM | DIY | 8 ch (`75A`) | Yes | `0–2` | **Yes** (CAN 2.0) | No | PC tool / Wi-Fi | **Open** |

*(Note: **Water Witch Inc.** makes single-channel capacitive marine bilge pump switches/alarms (`$60–$150`), not multi-channel vehicle digital switching.)*

### Strategic Verdict
- **Unique Moat:** No single commercial or open-source unit combines **native vehicle CAN-IHS (`125 kbps` + WUP sleep) + 8 true 4-state universal inputs + 100A PROFET switching w/ `IS` telemetry + built-in 5V addressable RGB & 10A 12V RGBW + MIT open ESP32-S3 firmware**. Replicating this off-the-shelf requires an `sPOD BantamX ($614+) + CANM8 ($120) + RGB/RGBW controllers ($100+) = $830+`.
- **Commercial Reality:** Consumer retail is crowded (`$269` Auxbeam, `$499` CarPlay Garmin) and carries FCC/EMC/load-dump/liability barriers. Launch **open-source first** on Rev A/B, validate demand via a **Rev B Tier 2/3 small-batch (Tindie / Crowd Supply)** run aimed at Jeep/4x4 DIY builders, and only invest in custom tooling/certifications if organic demand clearly warrants it.
