# Hardware — SwitchBot v1.0 Rev A (KiCad 9)

6-sheet hierarchical KiCad 9 schematic, project-local symbol & footprint libraries, and fully routed/verified 4-layer PCB setup for **SwitchBot v1.0 Rev A**.

See the root [README.md](../README.md) for assembly/ordering instructions, [docs/SPECIFICATION.md](../docs/SPECIFICATION.md) for full electrical specifications, and [docs/BOM.csv](../docs/BOM.csv) for the master component BOM.

## Board & Manufacturing Specs

* **Dimensions & Mounting:** `150.0 × 100.0 mm` rounded rectangle (`R3.0 mm`), `4× M3` corner mounting holes (`H1–H4`) sized for the Hammond `1554VA2GYCL` IP67 enclosure.
* **Stackup:** 4-layer FR-4 (`1.6 mm`), **`JLC04161H-7628`** (`1 oz` outer `F.Cu`/`B.Cu`, `0.5 oz` inner `In1.Cu` `GND` / `In2.Cu` `+12V` & `+3V3`), matte-black soldermask, exposed `B.Mask` high-current bus-bar openings on `B.Cu` for optional solder/copper reinforcement.
* **Assembly Split (`319` BOM components + `4` mounting holes):**
  * **`298` SMT parts** (`56` lines: `218` Basic, `80` Extended) assembled top-side by JLCPCB Economic PCBA (all CPL rotations verified in `fab/jlc-cpl.csv`).
  * **`21` hand-solder / THT parts** (`U1`, `U12–U13`, `F3`, `JP1`, `J1–J16`) omitted from JLCPCB SMT to stay on Economic PCBA and avoid THT assembly surcharges.
* **DFM & Silkscreen Verification:** `0` ERC errors, `0` DRC errors, `0` unconnected nets, `0` schematic parity errors, `0` paste-over-drill across `870` `F.Paste` flashes × `840` drills, `743/743` vias `B.Mask`-tented, `99` top silkscreen labels/refs + OSHW badge, and bottom OSHW/MIT/`EXT 100A FUSE REQUIRED` badge.

## KiCad Project & Schematic Files

* [switchbot.kicad_pro](switchbot.kicad_pro) — KiCad 9 project with JLCPCB 4-layer design rules & netclasses (`PWR_100A`, `PWR_30A`, `PWR_15A`, `CAN_DIFF`)
* [switchbot.kicad_pcb](switchbot.kicad_pcb) — Routed 4-layer PCB layout (`743` vias, filled copper zones, verified silkscreen & `B.Mask` bus bars)
* [switchbot.kicad_sch](switchbot.kicad_sch) — Root sheet linking:
  * [power.kicad_sch](power.kicad_sch) — M6 battery studs (`J1–J2`), `SMDJ24CA`/`SMBJ24CA` TVS, `SS36C` reverse protection, `3V3_SYS` / `5V_AUX` (`LMR36520ADDAR`), `5V_CAN` (`TPS7B8150QDRVRQ1`), USB-C + `AP2112K-3.3` + `LM66200DRLR` ideal-diode OR-ing, `VBATT_SENSE`, NTC `TEMP_SENSE`
  * [mcu_and_io.kicad_sch](mcu_and_io.kicad_sch) — `ESP32-S3-WROOM-1-N16R8`, dual `CD74HC4051M96` MUXes, dual `TCA9555PWR` I2C expanders, `RESET`/`BOOT` (`SW2`/`SW1`), system status LEDs
  * [outputs_profet.kicad_sch](outputs_profet.kicad_sch) — 6× `BTS7004-1EPP` (15A) + 2× `BTS50015-1TAD` (30A), `IS` sense + `BAT54S` clamps, Green hardware-truth ON LEDs (`1N4148WS` + `10kΩ`), Red fault LEDs, 30A screw terminals (`J3–J10`)
  * [inputs_universal.kicad_sch](inputs_universal.kicad_sch) — 8× universal tri-state inputs (`SMAJ24CA` + biased divider + `BAT54S`), `BAT54A` + `LM393` (`U25`) comparator wake, `IGN_SENSE` wake, Amber activity LEDs, `J11`
  * [can_and_rgb.kicad_sch](can_and_rgb.kicad_sch) — Jeep JK CAN interface (`TCAN1044VDRQ1`, `ACT45B-510`, `PESD2CAN`, `JP1` split termination), 2× `SN74AHCT1G125DBVR` addressable RGB (`SMF6.0A`, `AO3400A`), 4× `AO4406A` 12V analog RGBW (`U21–U24`, `SS36C` flyback, `F3` 10A)
* [lib/switchbot.kicad_sym](lib/switchbot.kicad_sym) & [lib/switchbot.pretty/](lib/switchbot.pretty/) — Project-local symbol and custom footprint libraries

## Automation Pipeline (`hardware/scripts/`)

| Script | Purpose |
|---|---|
| [build_symbol_lib.py](scripts/build_symbol_lib.py) & [build_footprint_lib.py](scripts/build_footprint_lib.py) | Generate local KiCad 9 symbol & custom footprint libraries |
| [generate_schematic.py](scripts/generate_schematic.py) | Deterministically generate all 6 hierarchical `.kicad_sch` sheets |
| [place_pcb.py](scripts/place_pcb.py) & [sync_pcb_footprints.py](scripts/sync_pcb_footprints.py) | Floorplan component clusters, copper zones, RF keepout, `B.Mask` openings, and pad/via DFM geometry |
| [route_pcb.py](scripts/route_pcb.py) | Pre-route heavy power/GND trunks, run FreeRouting, restore 2oz/1oz-equivalent bus pours, and clean post-SES DRC |
| [clean_silkscreen.py](scripts/clean_silkscreen.py) | Collision-free top/bottom silkscreen, functional box borders, OSHW badges, and self-audit |
| [partcheck.py](scripts/partcheck.py) & [parts_catalog.py](scripts/parts_catalog.py) | Canonical BOM + live JLCPCB/LCSC catalog & stock validator |
| [build_fab.py](scripts/build_fab.py) & [export_jlcpcb_bom.py](scripts/export_jlcpcb_bom.py) | Fill zones, run ERC/DRC + parity, export Gerbers, drill zip, `jlc-bom.csv`, `jlc-cpl.csv`, `macrofab-*.csv`, `switchbot-revA.XYRS`, centered 1:1 USLetter fit-check PDF, schematic PDF, and 3D renders |
| [package_release.py](scripts/package_release.py) | Verify ERC/DRC freshness & bundle release zip into `dist/switchbot-v1.0-revA.zip` |

## Rebuilding Manufacturing Outputs

```bash
# From the repository root:
make check-parts   # Live-verify all 56 JLCPCB SMT LCSC part numbers & stock
make fab           # Full fab build (live partcheck, ERC/DRC, Gerbers, BOM/CPL/XYRS, PDFs, renders)
make fab-offline   # Same pipeline skipping network LCSC check
make release       # Package dist/switchbot-v1.0-revA.zip
```
