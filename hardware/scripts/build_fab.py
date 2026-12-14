#!/usr/bin/env python3
"""Build verified fabrication outputs (Gerbers, drill zip, JLCPCB/MacroFab BOM & CPL, 1:1 fit-check,
schematic PDF, ERC/DRC reports, and 3D renders) for SwitchBot v1.0 Rev C.

Modeled on c128-memory's common/buildlib.py:
  python3 hardware/scripts/build_fab.py                 # live partcheck + Economic PCBA + fab/ + docs/
  python3 hardware/scripts/build_fab.py --offline       # skip network partcheck
  python3 hardware/scripts/build_fab.py --standard-pcba # optional (U1 still excluded unless enabled)
"""

from __future__ import annotations
import argparse
import csv
import json
import math
import os
import re
import shutil
import subprocess
import sys
import zipfile
from collections import Counter
from pathlib import Path
from typing import Dict, List, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import partcheck
import parts_catalog

ROOT = Path(__file__).resolve().parent.parent.parent
HW_DIR = ROOT / "hardware"
PCB_PATH = HW_DIR / "switchbot.kicad_pcb"
SCH_PATH = HW_DIR / "switchbot.kicad_sch"
FAB_DIR = HW_DIR / "fab"
GBR_DIR = FAB_DIR / "gerbers"
DOCS_DIR = HW_DIR / "docs"
KICAD_CLI = Path("/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli")
KICAD_PY = Path("/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/3.9/bin/python3")

PROJECT = "switchbot-revC"
GERBER_LAYERS = "F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts"

# Standard KiCad IPC -> JLCPCB tape-and-reel 0-deg rotation correction offsets (degrees CCW)
JLC_ROTATION_OFFSETS = [
    (r"^(?:SOIC-|TSSOP-|Texas_HTSOP-|Infineon_PG-TSDSO-|SOT-583-8)", 270.0),
    (r"^(?:SOT-23-[56]|SOT-353_SC-70-5)$", 270.0),
    (r"^(?:SOT-23|SOT-223)", 180.0),
]

# Per-LCSC overrides where JLCPCB's tape-and-reel 0-deg library angle differs from the generic package rule
JLC_LCSC_ROTATION_OFFSETS: Dict[str, float] = {
    "C165948": 0.0,     # HRO TYPE-C-31-M-12 USB-C receptacle: JLCPCB preview confirmed 0 offset (board -90 -> JLC 270: plug mouth LEFT, SMD pins RIGHT)
    "C141836": 180.0,   # TI TLV62569DBVR SOT-23-5: JLCPCB preview confirmed 90=UP, 180=LEFT, 270=DOWN -> 0=RIGHT (board 180 + 180 = JLC 0)
    "C5879014": 0.0,    # Kingbright APA1606MGC side-LED: JLCPCB preview confirmed 0 offset (board 90 -> JLC 90: - DOWN, + UP, lens LEFT)
    "C5878913": 0.0,    # Kingbright APA1606SYCK side-LED: JLCPCB preview confirmed 0 offset (board 90 -> JLC 90: - DOWN, + UP, lens LEFT)
    "C2886273": 180.0,  # DOWO SM8S28CA DO-218AB: JLCPCB preview confirmed board 90 + 180 -> JLC 270 (tab UP, lead DOWN)
}

# Per-LCSC footprint-local (dx_mm, dy_mm, KiCad Y-down) offset from footprint origin to JLCPCB's pickup/centroid center
JLC_LCSC_LOCAL_XY_OFFSETS: Dict[str, Tuple[float, float]] = {
    "C2886273": (-1.725, 0.0),  # DOWO DO-218AB centers at pad-center midpoint ((-6.35 + 2.90) / 2 = -1.725mm)
    "C165948": (0.0, -1.62),    # HRO TYPE-C-31-M-12 EasyEDA origin sits -1.62mm in KiCad local Y -> +1.62mm board X (Mid X = 5.42mm, centers gold pins on A1..B12 and pegs on X=6.40mm NPTH)
}


def jlc_rotation_offset(pkg: str, lcsc: str = "") -> float:
    if lcsc in JLC_LCSC_ROTATION_OFFSETS:
        return JLC_LCSC_ROTATION_OFFSETS[lcsc]
    for pat, off in JLC_ROTATION_OFFSETS:
        if re.match(pat, pkg):
            return off
    return 0.0


def run_cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([str(KICAD_CLI), *args], check=True, text=True, capture_output=True)


def fill_all_zones_if_possible() -> None:
    if not KICAD_PY.exists():
        print("Warning: KiCad pcbnew Python not found; assuming zones already filled.")
        return
    code = (
        "import pcbnew; "
        f"b = pcbnew.LoadBoard({str(PCB_PATH)!r}); "
        "pcbnew.ZONE_FILLER(b).Fill(b.Zones()); "
        f"b.Save({str(PCB_PATH)!r})"
    )
    subprocess.run([str(KICAD_PY), "-c", code], check=True, text=True, capture_output=True)


def run_erc_drc() -> None:
    erc_rpt = FAB_DIR / "erc.rpt"
    drc_rpt = FAB_DIR / "drc.rpt"
    erc_json = FAB_DIR / "erc.json"
    drc_json = FAB_DIR / "drc.json"

    run_cli("sch", "erc", "--severity-all", "-o", str(erc_rpt), str(SCH_PATH))
    run_cli("sch", "erc", "--severity-all", "--format", "json", "-o", str(erc_json), str(SCH_PATH))
    run_cli("pcb", "drc", "--schematic-parity", "--severity-all", "-o", str(drc_rpt), str(PCB_PATH))
    run_cli("pcb", "drc", "--schematic-parity", "--severity-all", "--format", "json", "-o", str(drc_json), str(PCB_PATH))

    erc_data = json.loads(erc_json.read_text(encoding="utf-8"))
    erc_real = [
        item
        for sh in erc_data.get("sheets", [])
        for item in sh.get("violations", [])
        if item["type"] != "lib_symbol_issues"
    ]
    if erc_real:
        raise RuntimeError(f"ERC check failed ({len(erc_real)} violations): {erc_real[:5]}")

    drc_data = json.loads(drc_json.read_text(encoding="utf-8"))
    drc_errors = [v for v in drc_data.get("violations", []) if v["severity"] == "error"]
    unconn = drc_data.get("unconnected_items", [])
    parity_errors = [
        p for p in drc_data.get("schematic_parity", [])
        if p["severity"] == "error" or p["type"] != "extra_footprint"
    ]
    warn_counts = Counter(v["type"] for v in drc_data.get("violations", []) if v["severity"] == "warning")

    if drc_errors or unconn or parity_errors:
        raise RuntimeError(
            f"DRC/Parity failed: errors={len(drc_errors)}, unconnected={len(unconn)}, parity_errors={len(parity_errors)}"
        )
    erc_json.unlink()
    drc_json.unlink()
    print(f"KiCad ERC/DRC: clean (0 errors, 0 unconnected, 0 parity errors; warnings={dict(warn_counts)})")


def write_docs_bom(items: List[Dict]) -> None:
    groups = parts_catalog.get_catalog_groups(PCB_PATH)
    out = DOCS_DIR / "bom.csv"
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["Qty", "References", "Value", "Footprint", "Manufacturer", "MPN", "LCSC", "Assembly", "Notes"])
        for g in groups:
            note = g.get("notes", "")
            if g["assembly"] in ("DNP_HAND", "HAND_GLOBAL"):
                tag = "HAND-SOLDER (not vendor SMT)"
                note = f"{tag}; {note}" if note else tag
            w.writerow([
                len(g["refs"]),
                " ".join(g["refs"]),
                g["comment"],
                g["footprint"],
                g["mfr"],
                g["mpn"],
                g["lcsc"],
                g["assembly"],
                note,
            ])
    docs_root_bom = ROOT / "docs" / "BOM.csv"
    shutil.copy2(out, docs_root_bom)
    print(f"Wrote {out.relative_to(ROOT)} & {docs_root_bom.relative_to(ROOT)} ({len(groups)} lines)")


def write_macrofab_xyrs(items: List[Dict], smt_refs: set) -> None:
    """Export native MacroFab .XYRS (tab-delimited, mils from bottom-left origin)."""
    board_h_mm = 96.0
    mils_per_mm = 1.0 / 0.0254

    query_code = f"""
import json, pcbnew
b = pcbnew.LoadBoard({str(PCB_PATH)!r})
out = {{}}
for fp in b.GetFootprints():
    xs, ys, has_smd = [], [], False
    for p in fp.Pads():
        pb = p.GetBoundingBox()
        xs.extend([pcbnew.ToMM(pb.GetLeft()), pcbnew.ToMM(pb.GetRight())])
        ys.extend([pcbnew.ToMM(pb.GetTop()), pcbnew.ToMM(pb.GetBottom())])
        if p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD:
            has_smd = True
    for g in fp.GraphicalItems():
        if g.GetLayer() == pcbnew.F_Fab and g.Type() != pcbnew.PCB_TEXT_T:
            gb = g.GetBoundingBox()
            xs.extend([pcbnew.ToMM(gb.GetLeft()), pcbnew.ToMM(gb.GetRight())])
            ys.extend([pcbnew.ToMM(gb.GetTop()), pcbnew.ToMM(gb.GetBottom())])
    if not xs:
        bb = fp.GetBoundingBox(False, False)
        w, h = pcbnew.ToMM(bb.GetWidth()), pcbnew.ToMM(bb.GetHeight())
    else:
        w, h = max(xs) - min(xs), max(ys) - min(ys)
    pos = fp.GetPosition()
    out[fp.GetReference()] = [pcbnew.ToMM(pos.x), pcbnew.ToMM(pos.y), fp.GetOrientationDegrees(), "SMT" if has_smd else "PTH", w, h]
print(json.dumps(out))
"""
    res = subprocess.run([str(KICAD_PY), "-c", query_code], check=True, text=True, capture_output=True)
    fp_info = json.loads(res.stdout.strip().splitlines()[-1])

    def clean_field(s: str) -> str:
        return " ".join(str(s).replace("\t", " ").splitlines()).strip()

    xyrs_path = FAB_DIR / f"{PROJECT}.XYRS"
    pop_cnt = 0
    dnp_cnt = 0
    with xyrs_path.open("w", newline="\n", encoding="utf-8") as fh:
        fh.write("#Designator\tX-Loc\tY-Loc\tRotation\tSide\tType\tX-Size\tY-Size\tValue\tFootprint\tPopulate\tMPN\n")
        for it in items:
            ref = it["ref"]
            if ref not in fp_info:
                raise RuntimeError(f"Missing footprint {ref} in PCB when exporting {xyrs_path.name}")
            cx_mm, cy_mm, rot_deg, mtype, w_mm, h_mm = fp_info[ref]
            x_mils = cx_mm * mils_per_mm
            y_mils = (board_h_mm - cy_mm) * mils_per_mm
            rot = rot_deg % 360.0
            if abs(rot) < 1e-6 or abs(rot - 360.0) < 1e-6:
                rot = 0.0
            pop = "1" if ref in smt_refs else "0"
            if pop == "1":
                pop_cnt += 1
            else:
                dnp_cnt += 1
            row = [
                ref,
                f"{x_mils:.2f}",
                f"{y_mils:.2f}",
                f"{rot:.2f}",
                "Top",
                mtype,
                f"{w_mm * mils_per_mm:.2f}",
                f"{h_mm * mils_per_mm:.2f}",
                clean_field(it["comment"]),
                clean_field(it["footprint"]),
                pop,
                clean_field(it["mpn"]),
            ]
            fh.write("\t".join(row) + "\n")

    print(f"MacroFab XYRS: {xyrs_path.relative_to(ROOT)} ({len(items)} rows: {pop_cnt} Populate=1, {dnp_cnt} Populate=0)")


def write_mouser_boms() -> None:
    """Generate 1-board and 2-board Rev C Mouser BOM CSVs for off-SMT hand-soldered parts."""
    per_board = [
        ("356-ESP32-S3WRM1N8R2", 1),  # ESP32-S3-WROOM-1-N8R2 MCU module (8MB Flash + 2MB Quad PSRAM, -40..+85C)
        ("538-43045-0222", 1),        # J1: Micro-Fit 3.0 2x1 R/A locking header, select gold (12V PWR)
        ("538-43025-0200", 1),        # J1 mating Micro-Fit 3.0 2x1 receptacle housing (dual-row TPA starts at 4-pos)
        ("538-43045-1022", 1),        # J3: Micro-Fit 3.0 2x5 R/A locking header, select gold (OUTPUT 1-10)
        ("538-172952-1001", 1),       # J3 mating TPA plug housing 2x5
        ("538-172953-1001", 2),       # J3 TPA lock clips (1 per row)
        ("538-43045-1222", 1),        # J11: Micro-Fit 3.0 2x6 R/A locking header, select gold (INPUTS)
        ("538-172952-1201", 1),       # J11 mating TPA plug housing 2x6
        ("538-172953-1201", 2),       # J11 TPA lock clips (1 per row)
        ("538-43045-0423", 1),        # J12: Micro-Fit 3.0 2x2 R/A locking header, 30uin select gold (CAN-IHS)
        ("538-172952-0401", 1),       # J12 mating TPA plug housing 2x2
        ("538-172953-0401", 2),       # J12 TPA lock clips (1 per row)
        ("538-43045-0622", 1),        # J13: Micro-Fit 3.0 2x3 R/A locking header, select gold (5V RGB)
        ("538-172952-0601", 1),       # J13 mating TPA plug housing 2x3
        ("538-172953-0601", 2),       # J13 TPA lock clips (1 per row)
        ("538-43030-0008", 40),       # Micro-Fit 3.0 select-gold female crimp terminals 24-20 AWG (34 pins max + spares)
    ]
    for boards in (1, 2):
        path = FAB_DIR / (f"mouser-{boards}board.csv" if boards == 1 else f"mouser-{boards}boards.csv")
        with path.open("w", newline="\n", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["Mouser Part Number", "Quantity 1"])
            for pn, qty in per_board:
                w.writerow([pn, qty * boards])
    print("Mouser BOMs: hardware/fab/mouser-1board.csv & mouser-2boards.csv (Rev C)")


def write_jlc_and_macrofab(items: List[Dict]) -> None:
    groups = parts_catalog.get_catalog_groups(PCB_PATH)
    smt_groups = [g for g in groups if g["assembly"] in ("JLCPCB_BASIC", "JLCPCB_EXTENDED")]
    smt_refs = {r for g in smt_groups for r in g["refs"]}
    lcsc_by_ref = {ref: g["lcsc"] for g in smt_groups for ref in g["refs"]}

    jlc_bom = FAB_DIR / "jlc-bom.csv"
    with jlc_bom.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
        for g in smt_groups:
            w.writerow([g["comment"], ",".join(g["refs"]), g["footprint"], g["lcsc"]])

    raw_pos = FAB_DIR / "_pos_raw.csv"
    run_cli("pcb", "export", "pos", "--side", "front", "--format", "csv", "--units", "mm", "--smd-only", "-o", str(raw_pos), str(PCB_PATH))
    with raw_pos.open(encoding="utf-8") as fh:
        pos_rows = list(csv.DictReader(fh))
    raw_pos.unlink()

    pos_by_ref = {r["Ref"]: r for r in pos_rows}
    missing = sorted(smt_refs - set(pos_by_ref.keys()))
    if missing:
        raise RuntimeError(f"Missing SMD refs in kicad-cli pos export: {missing}")

    jlc_cpl = FAB_DIR / "jlc-cpl.csv"
    with jlc_cpl.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        for r in pos_rows:
            if r["Ref"] in smt_refs:
                lcsc = lcsc_by_ref.get(r["Ref"], "")
                pcb_rot = float(r["Rot"])
                px, py = float(r["PosX"]), float(r["PosY"])
                if lcsc in JLC_LCSC_LOCAL_XY_OFFSETS:
                    lx, ly = JLC_LCSC_LOCAL_XY_OFFSETS[lcsc]
                    rad = math.radians(pcb_rot)
                    ly_cart = -ly
                    px += lx * math.cos(rad) - ly_cart * math.sin(rad)
                    py += lx * math.sin(rad) + ly_cart * math.cos(rad)
                rot = (pcb_rot + jlc_rotation_offset(r.get("Package", ""), lcsc)) % 360.0
                w.writerow([r["Ref"], f"{px:.6f}mm", f"{py:.6f}mm", "Top", "%g" % (0.0 if abs(rot) < 1e-6 else rot)])

    mf_bom = FAB_DIR / "macrofab-bom.csv"
    with mf_bom.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["Designator", "Quantity", "Manufacturer", "Part Number", "Description"])
        for it in items:
            qty = 1 if it["ref"] in smt_refs else 0
            w.writerow([it["ref"], qty, it["mfr"], it["mpn"], it["comment"]])

    mf_cpl = FAB_DIR / "macrofab-cpl.csv"
    with mf_cpl.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        for r in pos_rows:
            if r["Ref"] in smt_refs:
                rot = float(r["Rot"]) % 360.0
                w.writerow([r["Ref"], r["PosX"] + "mm", r["PosY"] + "mm", "Top", "%g" % (0.0 if abs(rot) < 1e-6 else rot)])

    write_macrofab_xyrs(items, smt_refs)

    basic_cnt = sum(len(g["refs"]) for g in smt_groups if g["assembly"] == "JLCPCB_BASIC")
    ext_cnt = sum(len(g["refs"]) for g in smt_groups if g["assembly"] == "JLCPCB_EXTENDED")
    hand_cnt = len(items) - len(smt_refs)
    print(
        f"JLCPCB SMT BOM/CPL: {len(smt_groups)} lines / {len(smt_refs)} SMD parts "
        f"({basic_cnt} Basic, {ext_cnt} Extended); {hand_cnt} hand-solder/THT excluded from SMT"
    )


def export_gerbers_and_pdfs() -> None:
    if GBR_DIR.exists():
        shutil.rmtree(GBR_DIR)
    GBR_DIR.mkdir(parents=True, exist_ok=True)

    run_cli("pcb", "export", "gerbers", "--layers", GERBER_LAYERS, "--subtract-soldermask", "-o", str(GBR_DIR) + "/", str(PCB_PATH))
    run_cli(
        "pcb", "export", "drill",
        "--format", "excellon",
        "--excellon-separate-th",
        "--generate-map",
        "--map-format", "pdf",
        "-o", str(GBR_DIR) + "/",
        str(PCB_PATH),
    )

    zpath = FAB_DIR / f"{PROJECT}-gerbers.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for fn in sorted(GBR_DIR.iterdir()):
            if fn.is_file():
                z.write(fn, fn.name)

    centered_pcb = Path("/tmp/switchbot_fitcheck_centered.kicad_pcb")
    try:
        center_code = f"""
import pcbnew
from pathlib import Path
b = pcbnew.LoadBoard({str(PCB_PATH)!r})
delta = pcbnew.VECTOR2I(int(pcbnew.FromMM(90.20)), int(pcbnew.FromMM(59.95)))
for fp in b.GetFootprints():
    fp.Move(delta)
for tr in b.GetTracks():
    tr.Move(delta)
for d in b.GetDrawings():
    d.Move(delta)
for z in b.Zones():
    z.Move(delta)
b.Save({str(centered_pcb)!r})
txt = Path({str(centered_pcb)!r}).read_text(encoding='utf-8')
txt = txt.replace('(paper "A4")', '(paper "USLetter")', 1)
Path({str(centered_pcb)!r}).write_text(txt, encoding='utf-8')
"""
        subprocess.run([str(KICAD_PY), "-c", center_code], check=True, text=True, capture_output=True)
        run_cli(
            "pcb", "export", "pdf",
            "--layers", "Edge.Cuts,F.Fab,F.SilkS",
            "--sp",
            "--exclude-value",
            "--black-and-white",
            "--drill-shape-opt", "2",
            "-o", str(FAB_DIR / f"{PROJECT}-fit-check-1to1.pdf"),
            str(centered_pcb),
        )
    finally:
        if centered_pcb.exists():
            centered_pcb.unlink()
    run_cli("sch", "export", "pdf", "-o", str(FAB_DIR / f"{PROJECT}-schematic.pdf"), str(SCH_PATH))
    print(f"Gerbers: {zpath.relative_to(ROOT)} ({len(list(GBR_DIR.iterdir()))} files)")


def export_renders() -> None:
    for side in ("top", "bottom"):
        out = DOCS_DIR / f"pcb_{side}.png"
        run_cli(
            "pcb", "render",
            "--side", side,
            "--width", "2000",
            "--height", "2000",
            "--quality", "high",
            "-o", str(out),
            str(PCB_PATH),
        )
    print(f"Renders: hardware/docs/pcb_top.png & pcb_bottom.png")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--offline", action="store_true", help="Skip live JLCPCB catalog check")
    args = ap.parse_args()

    FAB_DIR.mkdir(parents=True, exist_ok=True)
    DOCS_DIR.mkdir(parents=True, exist_ok=True)

    groups = parts_catalog.get_catalog_groups(PCB_PATH)
    ok, lines = partcheck.verify_parts(groups, offline=args.offline)
    print("\n".join(lines))
    if not ok:
        sys.exit(1)

    fill_all_zones_if_possible()
    run_erc_drc()
    items = parts_catalog.iter_board_components(PCB_PATH)
    write_docs_bom(items)
    write_jlc_and_macrofab(items)
    write_mouser_boms()
    export_gerbers_and_pdfs()
    export_renders()
    subprocess.run([sys.executable, str(HW_DIR / "scripts" / "export_jlcpcb_bom.py")], check=True)
    print("Full SwitchBot Rev C fabrication build complete.")


if __name__ == "__main__":
    main()
