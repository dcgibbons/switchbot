# Hardware — SwitchBot v1.0 Rev C (KiCad 9)

6-sheet hierarchical KiCad 9 schematic, project-local symbol & footprint libraries, and fully routed/verified 4-layer PCB setup for **SwitchBot v1.0 Rev C** (in-cab controller for external Bussmann `15303-2-2-4` RTMR).

See the root [README.md](../README.md) for assembly/ordering instructions, [docs/SPECIFICATION.md](../docs/SPECIFICATION.md) for full electrical specifications, and [docs/BOM.csv](../docs/BOM.csv) for the master component BOM.

## Board & Manufacturing Specs

* **Dimensions & Mounting:** `99.0 × 96.0 mm` rounded rectangle (`R2.0 mm`, `< 100 × 100 mm` tier), `4× M3` corner mounting holes (`H1–H4`, `MountingHole_3.2mm_M3_ISO14580`) on a symmetric **`90.0 × 87.0 mm`** grid (`(4.5, 4.5)`, `(94.5, 4.5)`, `(4.5, 91.5)`, `(94.5, 91.5)`) for a slim custom 3D-printed ASA case.
* **Stackup:** 4-layer FR-4 (`1.6 mm`), **`JLC04161H-7628`** (`1 oz` outer `F.Cu`/`B.Cu`, `0.5 oz` inner `In1.Cu` `GND` / `In2.Cu` `+3V3` + `V_5V_SYS` island).
* **Assembly Split (`231` BOM components + `4` mounting holes = `235` footprints):**
  * **`225` SMT parts** (`52` JLCPCB BOM lines: `172` Basic across `30` lines, `53` Extended across `22` lines) assembled top-side by JLCPCB Economic PCBA (IPC package CPL rotation offsets in `scripts/build_fab.py` — inspect polarized and side-emitting `APA1606` parts in JLCPCB's 2D/3D preview before checkout; see root [README.md](../README.md#L30-L39)).
  * **`6` hand-solder / THT parts** (`U1` `ESP32-S3-WROOM-1-N8`, `J1/J3/J11/J12/J13` Molex Micro-Fit 3.0 `43045-*` dual-row right-angle select-gold TPA locking headers) omitted from JLCPCB SMT to stay on Economic PCBA and avoid THT assembly surcharges.
* **DFM & Silkscreen Verification:** `0` ERC errors, `0` DRC errors, `0` `hole_to_hole` errors, `0` unconnected pads, `0` schematic parity errors, `0` via-in-pad collisions, `0` `text_height` warnings on `F.SilkS`/`B.SilkS`, `U1` single `2.5 mm` center thermal hole, and `U2` multi-window `57.5%` `F.Paste` / `J16` `S1` shield `F.Paste`.

## KiCad Project & Schematic Files

* [switchbot.kicad_pro](switchbot.kicad_pro) — KiCad 9 project with JLCPCB 4-layer design rules & netclasses (`PWR_MED`, `OUT_DRAIN`, `CAN_DIFF`)
* [switchbot.kicad_pcb](switchbot.kicad_pcb) — Routed 4-layer PCB layout (`99.0 × 96.0 mm`, filled zones, verified silkscreen)
* [switchbot.kicad_sch](switchbot.kicad_sch) — Root sheet linking:
  * [power.kicad_sch](power.kicad_sch) — Pluggable 12V entry (`J1` `2×1` Micro-Fit 3.0 `43045-0222`), `SM8S28CA` (`D1`, DO-218AB `6.6 kW` load-dump TVS), `1.5A 60V` resettable PTC (`F1` `BSMD2920-150-60V`), `B360A-13-F` rev-pol Schottky (`D31`), `100% X7R/C0G` ceramics, `LMR36520ADDAR` (`5.00V`), dual `SS34` OR-ing, `TLV62569DBVR` (`3.33V`), `Q11` `AO3401A` sleep-cutoff `V_3V3_BIAS`, USB-C + `USBLC6-2SC6`, `VBATT_SENSE` (`470kΩ/100kΩ` + `BAV99` `D16`)
  * [mcu_and_io.kicad_sch](mcu_and_io.kicad_sch) — `ESP32-S3-WROOM-1-N8` (`-40..+85 °C`), `CD74HC4051M96` input MUX (`U15`), `RESET`/`BOOT` (`SW2`/`SW1`), left-edge side-emitting status LEDs (`PWR`/`CAN` `APA1606MGC`, `HB` `APA1606SYCK`, `330 Ω`)
  * [outputs_lowside.kicad_sch](outputs_lowside.kicad_sch) — `3× SN74AHCT125DR` (`U16–U18` `5.00V` CMOS drivers) → `10× NCV8402ASTT1G` (`42V / 2A` automotive self-protected SmartFETs w/ dedicated `F.Cu` drain spreaders) + Green hardware-truth ON LEDs (`LED33–42`), single `J3` (`2×5` `43045-1022`: `OUT1–OUT10`)
  * [inputs_universal.kicad_sch](inputs_universal.kicad_sch) — `8×` identical universal 4-state inputs (`1kΩ 1206` surge + `SMAJ28CA` + `100k/100k/100k` divider + `BAV99` clamps to matched-die Sziklai `Q13/Q14/Q15` `V_ADC_CLAMP` `~2.81V`), `IGN_SENSE` deep-sleep wake (`1kΩ 1206` + `SMAJ28CA` + `33kΩ/22kΩ`), `J11` (`2×6` Micro-Fit 3.0 `43045-1222`)
  * [can_and_rgb.kicad_sch](can_and_rgb.kicad_sch) — Jeep JK ISO 11898-3 CAN-IHS (`TJA1055T/3/1J` `U14` w/ `5.1kΩ` `R121` open-drain `RXD` PU, `5.1kΩ RTH/RTL`, `ACT45B-510` `L3`, `2× 100pF C0G`, `PESD2CAN,215` `D15`, `J12` `2×2`), `Q12` (`SS8050`) 5V `RGB_OE_N` shifter + `SN74AHCT125DR` (`U19`) + short-proof `400Ω 1206 (300Ω+100Ω) → 4× US1M (D70–D73) / 4.60V CJ431+BCP53-16 active shunt + SMBJ6.0A (D12) → 50mA 60V PTC F2/F3` addressable RGB (`J13` `2×3` Micro-Fit 3.0 `43045-0622`)
* [lib/switchbot.kicad_sym](lib/switchbot.kicad_sym) & [lib/switchbot.pretty/](lib/switchbot.pretty/) — Project-local symbol and custom footprint libraries

## Automation Pipeline (`hardware/scripts/`)

| Script | Purpose |
|---|---|
| [build_symbol_lib.py](scripts/build_symbol_lib.py) & [build_footprint_lib.py](scripts/build_footprint_lib.py) | Generate local KiCad 9 symbol & custom footprint libraries |
| [generate_schematic.py](scripts/generate_schematic.py) | Deterministically generate all 6 hierarchical `.kicad_sch` sheets |
| [place_pcb.py](scripts/place_pcb.py) & [sync_pcb_footprints.py](scripts/sync_pcb_footprints.py) | Floorplan component clusters (`99×96mm`), copper zones, RF keepout, and DFM pad/paste fixes |
| [route_pcb.py](scripts/route_pcb.py) | Pre-route power/drain trunks, run FreeRouting, clean post-SES tracks, stitch islands, and verify unbroken planes |
| [clean_silkscreen.py](scripts/clean_silkscreen.py) | Collision-free top/bottom silkscreen avoiding component bodies, pads, AND all via drills |
| [partcheck.py](scripts/partcheck.py) & [parts_catalog.py](scripts/parts_catalog.py) | Canonical BOM + live JLCPCB/LCSC catalog & stock validator |
| [build_fab.py](scripts/build_fab.py) & [export_jlcpcb_bom.py](scripts/export_jlcpcb_bom.py) | Fill zones, run ERC/DRC + parity, export Gerbers, drill zip, JLCPCB/MacroFab/Mouser BOMs, centered 1:1 USLetter fit-check PDF, schematic PDF, and 3D renders |
| [package_release.py](scripts/package_release.py) | Verify ERC/DRC freshness & bundle release zip into `dist/switchbot-v1.0-revC.zip` |

## Rebuilding Manufacturing Outputs

```bash
# From the repository root:
make check-parts   # Live-verify all JLCPCB SMT LCSC part numbers & stock
make fab           # Full fab build (live partcheck, ERC/DRC, Gerbers, BOM/CPL/XYRS/Mouser, PDFs, renders)
make fab-offline   # Same pipeline skipping network LCSC check
make release       # Package dist/switchbot-v1.0-revC.zip
```
