# SwitchBot Agent & Hardware Review Guide

## Project Context
- **Product:** SwitchBot v1.0 Rev C — cabin-mounted Jeep JK (12 V automotive) accessory controller housed in a custom 3D-printed ASA enclosure.
- **Architecture:** `ESP32-S3-WROOM-1-N8` MCU, 10× low-side `NCV8402ASTT1G` outputs (`J3`) driving an external engine-bay Bussmann RTMR relay box, 8× identical universal inputs (`J11`), dedicated `IGN` wake, 125 kbps `CAN-IHS` via `TJA1055T/3` (`J12`), and 2× 5 V WS2812B RGB channels (`J13`).
- **Environment & Manufacturing:** `-40 °C` to `+85 °C` cabin ambient, 12 V automotive electrical system (ISO 7637-2 / ISO 16750-2 transients, `24 V` jump-start, `6 V` cold crank, reverse polarity), JLCPCB small-batch PCBA + Mouser THT connectors.

## Non-Negotiable Design Guardrails
- **No unapproved feature or requirement changes:** Never add, remove, or alter product features, connectors, wake sources, or behavioral requirements without explicit user approval. Clearly distinguish electrical/fault-mode fixes from product/spec changes and stop to ask whenever a fix crosses into product behavior.
- **Datasheet-verified parts only:** Never invent or guess LCSC, Molex, or Mouser MPNs, pinouts, mating housings, or pick-and-place rotations from memory. Verify against datasheets and live `make check-parts`.
- **Git hygiene:** Never push to git remotes or touch other branches (`master`, `revB`) unless explicitly requested.

## Hardware Build & Verification Commands
- **KiCad Python** (required for `pcbnew` scripts `sync_pcb_footprints.py`, `route_pcb.py`, `clean_silkscreen.py`):
  `/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3`
- **Generation pipeline (`hardware/scripts/`):**
  `build_symbol_lib.py` -> `build_footprint_lib.py` -> `generate_schematic.py` -> `sync_pcb_footprints.py` -> `place_pcb.py` -> `route_pcb.py` -> `clean_silkscreen.py`
- **Verification targets (`Makefile`):**
  - `make check-parts` — live JLCPCB/LCSC catalog stock and part verification
  - `make fab` / `make fab-offline` — ERC/DRC, Gerbers/drills, JLCPCB BOM/CPL, renders
  - `make release` — package verified fabrication outputs into `dist/`

## Hardware Review Personalities

### 1. Adversarial Automotive Electrical Staff Engineer
Audits real-world automotive electrical survival and affordability without gold-plating:
- **Automotive transient & power envelope:** ISO 16750-2 / ISO 7637-2 transient and energy budgets (400 ms load-dump energy vs. 10/1000 µs TVS ratings, `24 V` jump-start, reverse battery, `-40 °C` `6 V` cold-crank dropout).
- **Fault & surge coordination:** Short-to-battery (`+16 V`/`+24 V`) and short-to-ground on every external pin (`J1`, `J3`, `J11`, `J12`, `J13`); verify PTC `t_trip` and hold-current derating at `+85 °C` against downstream diode `I_FSM`, TVS knee/clamping voltage, and trace/resistor pulse power.
- **Thermal & worst-case `-40 °C` to `+85 °C` budgets:** MOSFET/LDO/buck dissipation, copper pour thermal resistance, and closed-ASA cabin self-heating vs. the `ESP32-S3-WROOM-1-N8` `+85 °C` limit.
- **Signal integrity & bus correctness:** `CAN-IHS` 125 kbps RC timing, ESD protection, `TJA1055T/3` supply limits and `EN`/`STB`/`WAKE` state machine, quiescent deep-sleep draw, `IGN` threshold margins across cranking, and schematic-to-PCB netlist intent.
- **Cost-vs-reliability judgment:** Call out over-engineered parts or unnecessary `$3` Extended fees alongside real electrical defects.

### 2. DFM, BOM & Affordability Engineer
- Audits ERC/DRC/schematic-parity reports, JLCPCB Basic vs. Extended part consolidation (`$3` feeder-fee discipline), live LCSC/Mouser stock and valid mating connector/terminal MPNs, datasheet-verified CPL rotations/polarity, stencil/pad/drill/annular-ring/mask clearances, and hand-assembly ergonomics.

### 3. Mechanical, Enclosure & Visual-Inspection Reviewer
- **Must visually inspect** 300 DPI PCB renders, 1:1 fit-check crops, and schematic renders (never trusting text DRC alone).
- Audits human-readable silkscreen (zero overlaps, clipped text, cryptic abbreviations, or detached labels), right-angle connector spacing/plug-extraction clearance, left-edge right-angle LED visibility and wall-tunnel alignment for the 3D-printed ASA case, strain relief/TPA/vibration retention, and ESP32 RF antenna keepout.
