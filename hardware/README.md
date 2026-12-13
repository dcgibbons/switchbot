# Hardware — SwitchBot v1.0 Rev C (KiCad 9)

6-sheet hierarchical KiCad 9 schematic, project-local symbol & footprint libraries, and fully routed/verified 4-layer PCB setup for **SwitchBot v1.0 Rev C** (in-cab controller for external Bussmann `15303-2-2-4` RTMR).

See the root [README.md](../README.md) for assembly/ordering instructions, [docs/SPECIFICATION.md](../docs/SPECIFICATION.md) for full electrical specifications, and [docs/BOM.csv](../docs/BOM.csv) for the master component BOM.

## Board & Manufacturing Specs

* **Dimensions & Mounting:** `126.0 × 72.0 mm` rounded rectangle (`R2.0 mm`), `4× M3` corner mounting holes (`H1–H4`, `MountingHole_3.2mm_M3_ISO14580`) on a symmetric **`117.0 × 63.0 mm`** grid (`(4.5, 4.5)`, `(121.5, 4.5)`, `(4.5, 67.5)`, `(121.5, 67.5)`) for a slim custom 3D-printed ASA case.
* **Stackup:** 4-layer FR-4 (`1.6 mm`), **`JLC04161H-7628`** (`1 oz` outer `F.Cu`/`B.Cu`, `0.5 oz` inner `In1.Cu` `GND` / `In2.Cu` `+3V3` + `V_5V_SYS` island).
* **Assembly Split (`227` BOM components + `4` mounting holes):**
  * **`219` SMT parts** (`50` lines: `157` Basic, `62` Extended) assembled top-side by JLCPCB Economic PCBA (all CPL rotations verified in `fab/jlc-cpl.csv`).
  * **`8` hand-solder / THT parts** (`U1` `ESP32-S3-WROOM-1-N8`, `J1/J3/J4/J11/J12/J13` Molex Micro-Fit 3.0 `43650-*` right-angle locking headers, `JP1` 2×2 header) omitted from JLCPCB SMT to stay on Economic PCBA and avoid THT assembly surcharges.
* **DFM & Silkscreen Verification:** `0` ERC errors, `0` DRC errors, `0` `text_height` warnings (`all F.SilkS ≥ 0.80 mm`), `0` unconnected nets, `0` schematic parity errors, `0` via-through-silkscreen collisions on `F.SilkS`/`B.SilkS`, and `U2` multi-window `57.5%` `F.Paste` / `J16` `S1` shield `F.Paste`.

## KiCad Project & Schematic Files

* [switchbot.kicad_pro](switchbot.kicad_pro) — KiCad 9 project with JLCPCB 4-layer design rules & netclasses (`PWR_MED`, `CAN_DIFF`)
* [switchbot.kicad_pcb](switchbot.kicad_pcb) — Routed 4-layer PCB layout (`126.0 × 72.0 mm`, filled zones, verified silkscreen)
* [switchbot.kicad_sch](switchbot.kicad_sch) — Root sheet linking:
  * [power.kicad_sch](power.kicad_sch) — Pluggable 12V entry (`J1` 1×2 Micro-Fit 3.0), `2A 63V` `F1` (`0466002.NRHF`), `SMDJ24CA` TVS, `SS36C` rev-pol, `LMR36520ADDAR` (`5.17V`), dual `SS34` OR-ing, `TLV62569DBVR` (`3.33V`), `Q11` `AO3401A` sleep-cutoff `V_3V3_BIAS`, USB-C + `USBLC6-2SC6`, `VBATT_SENSE`, NTC `TEMP_SENSE`
  * [mcu_and_io.kicad_sch](mcu_and_io.kicad_sch) — `ESP32-S3-WROOM-1-N8`, `CD74HC4051M96` input MUX (`U15`), `RESET`/`BOOT` (`SW2`/`SW1`), system status LEDs (`CAN`, `HB` Amber)
  * [outputs_lowside.kicad_sch](outputs_lowside.kicad_sch) — `10×` direct-GPIO `CJ2310` low-side MOSFETs + `SMAJ33A` `33V` unidirectional inductive clamps + Green hardware-truth ON LEDs (`LED33–42`), `J3` (`OUT1–5 + G`), `J4` (`OUT6–10 + G`)
  * [inputs_universal.kicad_sch](inputs_universal.kicad_sch) — `8×` universal 4-state inputs (`SMAJ24CA` + `100k/100k/100k` divider + `BAT54S` clamps to matched-die Sziklai `Q13/Q14/Q15` `V_ADC_CLAMP`), `8× 1N4148WS` + `47k/BAT54S` (`D73`) + `MCP6541` (`U25`) micropower wake (`1.35V` `WAKE_VREF`), `IGN_SENSE` wake, `J11` (`1×10` Micro-Fit 3.0)
  * [can_and_rgb.kicad_sch](can_and_rgb.kicad_sch) — Jeep JK CAN interface (`TCAN1044VDRQ1`, `ACT45B-510`, `PESD2CAN`, symmetric `JP1` 2×2 split termination `62Ω–JP1–62Ω` + `4.7nF` `C49`), `Q12` (`CJ2310`) 5V `RGB_OE_N` shifter + `2× SN74AHCT1G125DBVR` addressable RGB (`J13` `1×4` Micro-Fit 3.0, `USBLC6-2SC6`)
* [lib/switchbot.kicad_sym](lib/switchbot.kicad_sym) & [lib/switchbot.pretty/](lib/switchbot.pretty/) — Project-local symbol and custom footprint libraries

## Automation Pipeline (`hardware/scripts/`)

| Script | Purpose |
|---|---|
| [build_symbol_lib.py](scripts/build_symbol_lib.py) & [build_footprint_lib.py](scripts/build_footprint_lib.py) | Generate local KiCad 9 symbol & custom footprint libraries |
| [generate_schematic.py](scripts/generate_schematic.py) | Deterministically generate all 6 hierarchical `.kicad_sch` sheets |
| [place_pcb.py](scripts/place_pcb.py) & [sync_pcb_footprints.py](scripts/sync_pcb_footprints.py) | Floorplan component clusters (`126×72mm`), copper zones, RF keepout, and DFM pad/paste fixes |
| [route_pcb.py](scripts/route_pcb.py) | Pre-route power/drain trunks, run FreeRouting, clean post-SES tracks, and verify unbroken planes |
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
