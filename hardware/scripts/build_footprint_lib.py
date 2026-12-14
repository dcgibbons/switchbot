#!/usr/bin/env python3
"""Generate SwitchBot v1.0 Rev A custom KiCad 9 footprints in hardware/lib/switchbot.pretty."""

from __future__ import annotations
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parent.parent / "lib" / "switchbot.pretty"


ACT45B_MOD = """(footprint "L_TDK_ACT45B_1812_Horizontal"
\t(version 20241229)
\t(generator "switchbot_build_footprint_lib")
\t(generator_version "9.0")
\t(layer "F.Cu")
\t(descr "TDK ACT45B-510-2P-TL003 4.5x3.2mm CAN common-mode choke (recommended 5.9x3.2mm land pattern, horizontal 0-deg)")
\t(tags "choke common mode ACT45B 1812 CAN")
\t(property "Reference" "REF**"
\t\t(at 0 -2.6 0)
\t\t(layer "F.SilkS")
\t\t(effects
\t\t\t(font
\t\t\t\t(size 1 1)
\t\t\t\t(thickness 0.15)
\t\t\t)
\t\t)
\t)
\t(property "Value" "L_TDK_ACT45B_1812_Horizontal"
\t\t(at 0 2.6 0)
\t\t(layer "F.Fab")
\t\t(effects
\t\t\t(font
\t\t\t\t(size 1 1)
\t\t\t\t(thickness 0.15)
\t\t\t)
\t\t)
\t)
\t(property "Datasheet" "https://product.tdk.com/en/system/files/dam/doc/product/emc/emc/cmf_cmc/data_sheet/cmf_automotive_signal_act45b_en.pdf"
\t\t(at 0 0 0)
\t\t(layer "F.Fab")
\t\t(hide yes)
\t\t(effects
\t\t\t(font
\t\t\t\t(size 1.27 1.27)
\t\t\t\t(thickness 0.15)
\t\t\t)
\t\t)
\t)
\t(attr smd)
\t(fp_line
\t\t(start -2.25 -1.85)
\t\t(end 2.25 -1.85)
\t\t(stroke (width 0.12) (type solid))
\t\t(layer "F.SilkS")
\t)
\t(fp_line
\t\t(start -2.25 1.85)
\t\t(end 2.25 1.85)
\t\t(stroke (width 0.12) (type solid))
\t\t(layer "F.SilkS")
\t)
\t(fp_circle
\t\t(center -3.35 -1.15)
\t\t(end -3.15 -1.15)
\t\t(stroke (width 0.15) (type solid))
\t\t(fill yes)
\t\t(layer "F.SilkS")
\t)
\t(fp_rect
\t\t(start -2.25 -1.6)
\t\t(end 2.25 1.6)
\t\t(stroke (width 0.1) (type solid))
\t\t(fill none)
\t\t(layer "F.Fab")
\t)
\t(fp_rect
\t\t(start -3.2 -1.9)
\t\t(end 3.2 1.9)
\t\t(stroke (width 0.05) (type solid))
\t\t(fill none)
\t\t(layer "F.CrtYd")
\t)
\t(fp_text user "${REFERENCE}"
\t\t(at 0 0 0)
\t\t(layer "F.Fab")
\t\t(effects
\t\t\t(font
\t\t\t\t(size 0.8 0.8)
\t\t\t\t(thickness 0.12)
\t\t\t)
\t\t)
\t)
\t(pad "1" smd roundrect
\t\t(at -2.15 -1.15)
\t\t(size 1.6 0.9)
\t\t(layers "F.Cu" "F.Mask" "F.Paste")
\t\t(roundrect_rratio 0.15)
\t)
\t(pad "2" smd roundrect
\t\t(at 2.15 -1.15)
\t\t(size 1.6 0.9)
\t\t(layers "F.Cu" "F.Mask" "F.Paste")
\t\t(roundrect_rratio 0.15)
\t)
\t(pad "4" smd roundrect
\t\t(at 2.15 1.15)
\t\t(size 1.6 0.9)
\t\t(layers "F.Cu" "F.Mask" "F.Paste")
\t\t(roundrect_rratio 0.15)
\t)
\t(pad "3" smd roundrect
\t\t(at -2.15 1.15)
\t\t(size 1.6 0.9)
\t\t(layers "F.Cu" "F.Mask" "F.Paste")
\t\t(roundrect_rratio 0.15)
\t)
\t(embedded_fonts no)
)
"""


MKDS5_MOD = """(footprint "TerminalBlock_Phoenix_MKDS-5-2-7.62_1x02_P7.62mm_Horizontal"
\t(version 20241229)
\t(generator "switchbot_build_footprint_lib")
\t(generator_version "9.0")
\t(layer "F.Cu")
\t(descr "Terminal Block Phoenix Contact MKDS 5/ 2-7,62 (1868076), 2 pins, pitch 7.62mm, 32A IEC / 30A UL, size 15.24x12.5mm, drill 1.5mm, pad 3.2mm")
\t(tags "THT Terminal Block Phoenix MKDS-5 7.62mm 30A")
\t(property "Reference" "REF**"
\t\t(at 3.81 -7.6 0)
\t\t(layer "F.SilkS")
\t\t(effects
\t\t\t(font
\t\t\t\t(size 1 1)
\t\t\t\t(thickness 0.15)
\t\t\t)
\t\t)
\t)
\t(property "Value" "TerminalBlock_Phoenix_MKDS-5-2-7.62_1x02_P7.62mm_Horizontal"
\t\t(at 3.81 6.8 0)
\t\t(layer "F.Fab")
\t\t(effects
\t\t\t(font
\t\t\t\t(size 1 1)
\t\t\t\t(thickness 0.15)
\t\t\t)
\t\t)
\t)
\t(property "Datasheet" "https://www.phoenixcontact.com/en-us/products/printed-circuit-board-terminal-block-mkds-5-2-762-1868076"
\t\t(at 0 0 0)
\t\t(layer "F.Fab")
\t\t(hide yes)
\t\t(effects
\t\t\t(font
\t\t\t\t(size 1.27 1.27)
\t\t\t\t(thickness 0.15)
\t\t\t)
\t\t)
\t)
\t(attr through_hole)
\t(fp_rect
\t\t(start -3.81 -6.7)
\t\t(end 11.43 5.8)
\t\t(stroke (width 0.12) (type solid))
\t\t(fill none)
\t\t(layer "F.SilkS")
\t)
\t(fp_line
\t\t(start -3.81 2.6)
\t\t(end 11.43 2.6)
\t\t(stroke (width 0.12) (type solid))
\t\t(layer "F.SilkS")
\t)
\t(fp_line
\t\t(start -3.81 -4.4)
\t\t(end 11.43 -4.4)
\t\t(stroke (width 0.12) (type solid))
\t\t(layer "F.SilkS")
\t)
\t(fp_line
\t\t(start -3.81 -5.2)
\t\t(end -2.31 -6.7)
\t\t(stroke (width 0.12) (type solid))
\t\t(layer "F.SilkS")
\t)
\t(fp_rect
\t\t(start -3.81 -6.7)
\t\t(end 11.43 5.8)
\t\t(stroke (width 0.1) (type solid))
\t\t(fill none)
\t\t(layer "F.Fab")
\t)
\t(fp_circle
\t\t(center 0 0)
\t\t(end 2.2 0)
\t\t(stroke (width 0.1) (type solid))
\t\t(fill no)
\t\t(layer "F.Fab")
\t)
\t(fp_circle
\t\t(center 7.62 0)
\t\t(end 9.82 0)
\t\t(stroke (width 0.1) (type solid))
\t\t(fill no)
\t\t(layer "F.Fab")
\t)
\t(fp_rect
\t\t(start -4.31 -7.2)
\t\t(end 11.93 6.3)
\t\t(stroke (width 0.05) (type solid))
\t\t(fill none)
\t\t(layer "F.CrtYd")
\t)
\t(fp_text user "${REFERENCE}"
\t\t(at 3.81 3.6 0)
\t\t(layer "F.Fab")
\t\t(effects
\t\t\t(font
\t\t\t\t(size 1 1)
\t\t\t\t(thickness 0.15)
\t\t\t)
\t\t)
\t)
\t(pad "1" thru_hole roundrect
\t\t(at 0 0)
\t\t(size 3.2 3.2)
\t\t(drill 1.5)
\t\t(layers "*.Cu" "*.Mask")
\t\t(remove_unused_layers no)
\t\t(roundrect_rratio 0.1)
\t)
\t(pad "2" thru_hole circle
\t\t(at 7.62 0)
\t\t(size 3.2 3.2)
\t\t(drill 1.5)
\t\t(layers "*.Cu" "*.Mask")
\t\t(remove_unused_layers no)
\t)
\t(embedded_fonts no)
)
"""


DO218AB_SM8S_MOD = """(footprint "D_DO-218AB_SM8S"
\t(version 20241229)
\t(generator "switchbot_build_footprint_lib")
\t(generator_version "9.0")
\t(layer "F.Cu")
\t(descr "DO-218AB (SM8S28CA 6600W bidirectional automotive load-dump TVS, Liown/Vishay land pattern, 0-deg: Pad 1 lead left, Pad 2 heatsink tab right)")
\t(tags "TVS diode DO-218AB SM8S28CA load dump")
\t(property "Reference" "REF**"
\t\t(at 0 -6.6 0)
\t\t(layer "F.SilkS")
\t\t(effects
\t\t\t(font
\t\t\t\t(size 1 1)
\t\t\t\t(thickness 0.15)
\t\t\t)
\t\t)
\t)
\t(property "Value" "D_DO-218AB_SM8S"
\t\t(at 0 6.6 0)
\t\t(layer "F.Fab")
\t\t(effects
\t\t\t(font
\t\t\t\t(size 1 1)
\t\t\t\t(thickness 0.15)
\t\t\t)
\t\t)
\t)
\t(property "Datasheet" "https://wmsc.lcsc.com/wmsc/upload/file/pdf/v2/lcsc/2312271608_Liown-SM8S28CA_C2990550.pdf"
\t\t(at 0 0 0)
\t\t(layer "F.Fab")
\t\t(hide yes)
\t\t(effects
\t\t\t(font
\t\t\t\t(size 1.27 1.27)
\t\t\t\t(thickness 0.15)
\t\t\t)
\t\t)
\t)
\t(attr smd)
\t(fp_line
\t\t(start -2.2 -5.65)
\t\t(end 7.5 -5.65)
\t\t(stroke (width 0.12) (type solid))
\t\t(layer "F.SilkS")
\t)
\t(fp_line
\t\t(start -2.2 5.65)
\t\t(end 7.5 5.65)
\t\t(stroke (width 0.12) (type solid))
\t\t(layer "F.SilkS")
\t)
\t(fp_rect
\t\t(start -2.2 -5.0)
\t\t(end 7.5 5.0)
\t\t(stroke (width 0.1) (type solid))
\t\t(fill none)
\t\t(layer "F.Fab")
\t)
\t(fp_rect
\t\t(start -7.75 -1.35)
\t\t(end -2.2 1.35)
\t\t(stroke (width 0.1) (type solid))
\t\t(fill none)
\t\t(layer "F.Fab")
\t)
\t(fp_rect
\t\t(start -8.3 -5.55)
\t\t(end 8.3 5.55)
\t\t(stroke (width 0.05) (type solid))
\t\t(fill none)
\t\t(layer "F.CrtYd")
\t)
\t(fp_text user "${REFERENCE}"
\t\t(at 2.65 0 0)
\t\t(layer "F.Fab")
\t\t(effects
\t\t\t(font
\t\t\t\t(size 1 1)
\t\t\t\t(thickness 0.15)
\t\t\t)
\t\t)
\t)
\t(pad "1" smd roundrect
\t\t(at -6.35 0)
\t\t(size 3.3 3.5)
\t\t(layers "F.Cu" "F.Mask" "F.Paste")
\t\t(roundrect_rratio 0.1)
\t)
\t(pad "2" smd roundrect
\t\t(at 2.9 0)
\t\t(size 10.2 10.5)
\t\t(layers "F.Cu" "F.Mask" "F.Paste")
\t\t(roundrect_rratio 0.05)
\t\t(solder_paste_margin_ratio -0.15)
\t)
\t(embedded_fonts no)
)
"""


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    files = {
        "L_TDK_ACT45B_1812_Horizontal.kicad_mod": ACT45B_MOD,
        "TerminalBlock_Phoenix_MKDS-5-2-7.62_1x02_P7.62mm_Horizontal.kicad_mod": MKDS5_MOD,
        "D_DO-218AB_SM8S.kicad_mod": DO218AB_SM8S_MOD,
    }
    for name, body in files.items():
        (OUT_DIR / name).write_text(body, encoding="utf-8")
    print(f"Wrote {len(files)} footprints to {OUT_DIR}")


if __name__ == "__main__":
    main()
