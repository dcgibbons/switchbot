# SwitchBot v1.0 Rev C — 3D-Printed ASA Enclosure

Two-part automotive cabin enclosure generated directly from the exact mechanical coordinates of [switchbot.kicad_pcb](../hardware/switchbot.kicad_pcb) (`99.0 × 96.0 mm`).

| Base Tray (`switchbot_base.stl`) | Lid — Top Exterior | Lid — Underside (Print Orientation) |
| :---: | :---: | :---: |
| ![SwitchBot Base Tray](switchbot_base.png) | ![SwitchBot Lid Top](switchbot_lid_top.png) | ![SwitchBot Lid Underside](switchbot_lid_bottom.png) |

## Files

- [switchbot_enclosure.scad](switchbot_enclosure.scad) — Parametric OpenSCAD source (`Base`, `Lid`, `Assembled`, and `Exploded` views)
- [switchbot_base.stl](switchbot_base.stl) — Base tray (`105.2 × 102.2 × 22.0 mm` main body; `127.2 mm` across mounting ears; prints flat with zero supports)
- [switchbot_lid.stl](switchbot_lid.stl) — Top lid (`105.2 × 102.2 × 3.4 mm` plate, pre-oriented face-down for zero-support printing; assembled total height `25.4 mm`)
- [switchbot_base.png](switchbot_base.png) / [switchbot_lid_top.png](switchbot_lid_top.png) / [switchbot_lid_bottom.png](switchbot_lid_bottom.png) — Rendered previews of the two enclosure parts

## Key Features

- **5× Molex Micro-Fit 3.0 U-slots (`J3 OUTPUT 1-10`, `J1 PWR`, `J11 INPUTS`, `J12 CAN`, `J13 RGB`):** Open-top cutouts in the base wall (`z = 8.5..22.0 mm`) with latch-access notches on the lid lip — zero printing overhangs and easy plug unlatching.
- **USB-C Port (`J16`):** Horizontal `12.4 × 7.2 mm` chamfered stadium opening centered on the left wall.
- **Flush 1.75 mm Filament Light Pipes (Zero Cross-Bleed):**
  - **10× Channel LEDs (`1–10`):** Vertical `Ø1.95 mm` press-fit bores with integrated underside light-baffle funnels stopping `1.4 mm` above `LED33–LED42` (`Ø1.35 mm` inner stop shoulder).
  - **3× Side Status LEDs (`PWR`, `CAN`, `HB`):** Horizontal `Ø1.95 mm` press-fit bores on the left wall with `Ø1.35 mm` inner stops clear of `LED29/31/32`.
- **`RESET` & `BOOT` Access:** `Ø2.2 mm` pinholes with internal guide sleeves directly above `SW2` (`RESET`) and `SW1` (`BOOT`).
- **Embossed & Debossed Legends:**
  - **Side walls:** Raised embossed (`+0.5 mm`) labels directly beside/below every connector and status LED (`USB-C`, `PWR`, `CAN`, `HB`, `INPUTS`, `RGB`, `OUTPUT 1-10 ->`).
  - **Top lid:** `0.6 mm` debossed legends (`SWITCHBOT v1.0`, `OUTPUT 1-10`, `1–10`, `USB-C`, `PWR`, `CAN`, `HB`, `RESET`, `BOOT`, `INPUTS`, `CAN-IHS`, `5V RGB`) so the lid prints face-down cleanly with zero supports. Set `lid_text_style = "embossed"` in OpenSCAD if you want raised top text instead.
- **Cabin Thermal & Mounting Design:** Side-wall convection vents clear of the ESP32-S3 PCB antenna keepout, `4×` side mounting ears with `5.2 × 8.4 mm` M4/M5/zip-tie slots, and captive underside M3 hex-nut pockets (with a `0.2 mm` sacrificial bridge layer for clean overhangs — push the M3 screw through during assembly, or set `use_heatset_inserts = true` for `M3×5` heat-set inserts).

## Recommended Print Settings

- **Material:** **ASA** (black/charcoal or UV-stabilized natural; mandatory over PLA/PETG for `+85 °C` Jeep cabin glasshouse temperatures)
- **Supports:** **None (`0` supports)** — both STLs are already oriented flat on the build plate (`switchbot_lid.stl` is pre-flipped face-down)
- **Layer height:** `0.20 mm` (critical for the `0.2 mm` sacrificial bridge layer inside the M3 nut pockets)
- **Walls / Infill:** `4` perimeters (`~1.6 mm`), `25%` gyroid infill, `5–8 mm` brim recommended on ASA to prevent corner warping

## Hardware & Assembly Notes

| Item | Qty | Notes |
|---|---:|---|
| **M3 × 20 mm SHCS (DIN 912)** | 4 | Passes through lid counterbores, PCB `H1–H4`, and base standoffs |
| **M3 Hex Nut (DIN 934)** | 4 | Press into underside hex pockets (poke through the `0.2 mm` sacrificial bridge layer) |
| **Clear 1.75 mm PETG / PC Filament** | ~16 cm total | Cut `10× ~13.8 mm` stubs for lid channels `1–10` and `3× ~2.3 mm` stubs for side `PWR`/`CAN`/`HB` holes; press in until seated against the internal stop shoulder and trim/sand flush if desired |

## Re-exporting Custom Variants

```bash
SCAD="/Applications/OpenSCAD-2021.01.app/Contents/MacOS/OpenSCAD"
"$SCAD" -D 'part="base"' -D 'use_heatset_inserts=true' enclosure/switchbot_enclosure.scad -o enclosure/switchbot_base.stl
"$SCAD" -D 'part="lid"' -D 'lid_text_style="embossed"' -D 'print_orientation=false' enclosure/switchbot_enclosure.scad -o enclosure/switchbot_lid.stl
```
