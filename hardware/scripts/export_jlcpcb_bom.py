#!/usr/bin/env python3
"""Export full JLCPCB-annotated BOM CSV (hardware/jlcpcb_bom.csv) from parts_catalog.py."""

from __future__ import annotations
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import parts_catalog

HW_DIR = Path(__file__).resolve().parent.parent
OUT_BOM = HW_DIR / "jlcpcb_bom.csv"


def main() -> None:
    groups = parts_catalog.get_catalog_groups()
    total = sum(len(g["refs"]) for g in groups)
    rows = [
        {
            "Comment": g["comment"],
            "Designator": ",".join(g["refs"]),
            "Footprint": g["footprint"],
            "Qty": len(g["refs"]),
            "LCSC Part #": g["lcsc"],
            "Assembly": g["assembly"],
        }
        for g in groups
    ]

    with OUT_BOM.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["Comment", "Designator", "Footprint", "Qty", "LCSC Part #", "Assembly"])
        w.writeheader()
        w.writerows(rows)

    print(f"Exported {OUT_BOM} ({len(rows)} grouped lines, {total} total components)")


if __name__ == "__main__":
    main()
