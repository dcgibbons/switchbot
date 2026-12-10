#!/usr/bin/env python3
"""Export JLCPCB-ready assembly BOM (hardware/jlcpcb_bom.csv) from hardware/switchbot.kicad_pcb."""

from __future__ import annotations
import csv
import re
from collections import defaultdict
from pathlib import Path

HW_DIR = Path(__file__).resolve().parent.parent
PCB_PATH = HW_DIR / "switchbot.kicad_pcb"
OUT_BOM = HW_DIR / "jlcpcb_bom.csv"

# Verified LCSC Part Numbers & Assembly Tiers (Value -> (LCSC Part #, Assembly))
VERIFIED_MAP = {
    "ESP32-S3-WROOM-1-N16R8": ("C2913202", "JLCPCB_EXTENDED"),
    "LMR36520ADDAR": ("C2879422", "JLCPCB_EXTENDED"),
    "TPS7B8150QDRVRQ1": ("GLOBAL_SRC", "JLCPCB_GLOBAL_SRC"),
    "AP2112K-3.3": ("C51118", "JLCPCB_EXTENDED"),
    "BTS7004-1EPP": ("C534825", "JLCPCB_EXTENDED"),
    "BTS50015-1TAD": ("GLOBAL_SRC", "JLCPCB_GLOBAL_SRC"),
    "TCAN1044VDRQ1": ("C1852061", "JLCPCB_EXTENDED"),
    "CD74HC4051M96": ("C132065", "JLCPCB_EXTENDED"),
    "TCA9555PWR": ("C465732", "JLCPCB_EXTENDED"),
    "SN74AHCT1G125DBVR": ("C7484", "JLCPCB_EXTENDED"),
    "AO4406A": ("C693290", "JLCPCB_EXTENDED"),
    "USBLC6-2SC6": ("C7519", "JLCPCB_EXTENDED"),
    "BAT54S": ("C7420333", "JLCPCB_BASIC"),
    "BAT54A": ("C7502693", "JLCPCB_BASIC"),
    "SS36": ("C16015", "JLCPCB_EXTENDED"),
    "SS14": ("C2480", "JLCPCB_BASIC"),
    "BSS138": ("LCSC_SELECT", "JLCPCB_EXTENDED"),
    "SMDJ24CA": ("LCSC_SELECT", "JLCPCB_EXTENDED"),
    "SMBJ24CA": ("LCSC_SELECT", "JLCPCB_EXTENDED"),
    "SMAJ24CA": ("LCSC_SELECT", "JLCPCB_EXTENDED"),
    "SMF5.0A": ("LCSC_SELECT", "JLCPCB_EXTENDED"),
    "PESD2CAN": ("LCSC_SELECT", "JLCPCB_EXTENDED"),
    "BAS21": ("LCSC_SELECT", "JLCPCB_EXTENDED"),
    "1.1A_PTC": ("LCSC_SELECT", "JLCPCB_EXTENDED"),
    "1.0A_PTC": ("LCSC_SELECT", "JLCPCB_EXTENDED"),
    "10uH_3.5A": ("LCSC_SELECT", "JLCPCB_EXTENDED"),
    "ACT45B-510": ("LCSC_SELECT", "JLCPCB_EXTENDED"),
    "10k_NTC": ("LCSC_SELECT", "JLCPCB_EXTENDED"),
    "USB4085-GF-A": ("LCSC_SELECT", "JLCPCB_EXTENDED"),
    "BOOT": ("LCSC_SELECT", "JLCPCB_EXTENDED"),
    "RESET": ("LCSC_SELECT", "JLCPCB_EXTENDED"),
}

DNP_PREFIXES = ("J", "JP")


def ref_sort_key(ref: str):
    m = re.match(r"^([A-Za-z_]+)(\d+)$", ref)
    return (m.group(1), int(m.group(2))) if m else (ref, 0)


def classify_part(ref: str, val: str, fp: str) -> tuple[str, str]:
    if val in VERIFIED_MAP:
        return VERIFIED_MAP[val]
    if val == "10A_MINI" or ref.startswith(DNP_PREFIXES):
        return ("N/A", "DNP_HAND")
    if ref.startswith("LED"):
        return ("LCSC_SELECT", "JLCPCB_BASIC")
    if ref.startswith("R") or ref.startswith("C"):
        if "CP_Elec" in fp:
            return ("LCSC_SELECT", "JLCPCB_EXTENDED")
        return ("LCSC_SELECT", "JLCPCB_BASIC")
    return ("LCSC_SELECT", "JLCPCB_EXTENDED")


def main() -> None:
    txt = PCB_PATH.read_text(encoding="utf-8")
    blocks = re.split(r"(?=\n\t\(footprint )", txt)[1:]
    grouped: dict[tuple[str, str, str, str], list[str]] = defaultdict(list)
    total = 0

    for b in blocks:
        fp = re.search(r'\(footprint "([^"]+)"', b).group(1)
        ref = re.search(r'\(property "Reference" "([^"]+)"', b).group(1)
        val = re.search(r'\(property "Value" "([^"]+)"', b).group(1)
        if ref.startswith("H"):
            continue
        total += 1
        lcsc, asm = classify_part(ref, val, fp)
        fp_short = fp.split(":", 1)[-1]
        grouped[(val, fp_short, lcsc, asm)].append(ref)

    assert total == 293, f"Expected 293 components (excl. H1-H4), found {total}"

    rows = []
    for (val, fp_short, lcsc, asm), refs in sorted(grouped.items(), key=lambda kv: ref_sort_key(sorted(kv[1], key=ref_sort_key)[0])):
        refs_sorted = sorted(refs, key=ref_sort_key)
        rows.append({
            "Comment": val,
            "Designator": ",".join(refs_sorted),
            "Footprint": fp_short,
            "Qty": len(refs_sorted),
            "LCSC Part #": lcsc,
            "Assembly": asm,
        })

    with OUT_BOM.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["Comment", "Designator", "Footprint", "Qty", "LCSC Part #", "Assembly"])
        w.writeheader()
        w.writerows(rows)

    print(f"Exported {OUT_BOM} ({len(rows)} grouped lines, {total} total components)")


if __name__ == "__main__":
    main()
