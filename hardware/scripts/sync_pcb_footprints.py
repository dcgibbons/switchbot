#!/usr/bin/env python3
"""Sync footprints, values, hierarchical paths, and DFM paste/via settings on switchbot.kicad_pcb."""

from __future__ import annotations
import argparse
import re
from pathlib import Path
from typing import Dict, Tuple

import pcbnew

HW_DIR = Path(__file__).resolve().parent.parent
PCB_PATH = HW_DIR / "switchbot.kicad_pcb"
NET_PATH = HW_DIR / "build" / "switchbot.net"
LOCAL_FP_ROOT = HW_DIR / "lib"
KICAD_FP_ROOT = Path("/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints")


def parse_components(net_path: Path) -> Dict[str, Dict[str, str]]:
    txt = net_path.read_text(encoding="utf-8")
    comps: Dict[str, Dict[str, str]] = {}
    for m in re.finditer(r'\(comp\s+\(ref\s+"([^"]+)"\)(.*?)\)\s*(?=\(comp\s+|\)\s*\))', txt, re.S):
        ref = m.group(1)
        blk = m.group(2)
        val = re.search(r'\(value\s+"([^"]*)"\)', blk).group(1)
        fp = re.search(r'\(footprint\s+"([^"]*)"\)', blk).group(1)
        sp_m = re.search(r'\(sheetpath\s+\(names\s+"([^"]*)"\)\s+\(tstamps\s+"([^"]*)"\)\)', blk)
        s_names = sp_m.group(1) if sp_m else "/"
        s_tstamps = sp_m.group(2) if sp_m else "/"
        sf_m = re.search(r'\(property\s+\(name\s+"Sheetfile"\)\s+\(value\s+"([^"]*)"\)\)', blk)
        s_file = sf_m.group(1) if sf_m else "switchbot.kicad_sch"
        ts_m = re.search(r'\(tstamps\s+"([^"]+)"\)\s*$', blk)
        comp_ts = ts_m.group(1) if ts_m else ""
        full_path = f"{s_tstamps.rstrip('/')}/{comp_ts}" if comp_ts else s_tstamps
        comps[ref] = {
            "value": val,
            "fp": fp,
            "sheetname": s_names,
            "sheetfile": s_file,
            "path": full_path,
        }
    return comps


def load_canonical_fp(fp_id: str) -> pcbnew.FOOTPRINT:
    lib, name = fp_id.split(":", 1)
    local_dir = LOCAL_FP_ROOT / f"{lib}.pretty"
    stock_dir = KICAD_FP_ROOT / f"{lib}.pretty"
    lib_dir = local_dir if (local_dir / f"{name}.kicad_mod").exists() else stock_dir
    if not lib_dir.exists():
        raise FileNotFoundError(f"Missing footprint library: {lib_dir}")
    fp = pcbnew.FootprintLoad(str(lib_dir), name)
    if fp is None:
        raise RuntimeError(f"Failed to load footprint {fp_id} from {lib_dir}")
    fp.SetFPID(pcbnew.LIB_ID(lib, name))
    return fp


def _strip_all_fpaste(fp: pcbnew.FOOTPRINT) -> None:
    """Remove F.Paste apertures from hand-soldered SMD footprints (U1, U12, U13)."""
    for p in list(fp.Pads()):
        lset = p.GetLayerSet()
        seq = list(lset.Seq())
        if seq == [pcbnew.F_Paste]:
            fp.Delete(p)
        elif lset.Contains(pcbnew.F_Paste):
            new_lset = pcbnew.LSET()
            for lid in seq:
                if lid != pcbnew.F_Paste:
                    new_lset.AddLayer(lid)
            p.SetLayerSet(new_lset)


def _lset_without(lset: pcbnew.LSET, drop_layers: Tuple[int, ...]) -> pcbnew.LSET:
    new_lset = pcbnew.LSET()
    for lid in lset.Seq():
        if lid not in drop_layers:
            new_lset.AddLayer(lid)
    return new_lset


def apply_dfm_pad_fixes(board: pcbnew.BOARD) -> None:
    """Fix HAND_GLOBAL F.Paste, PowerPAD via tenting/windowpaning, and eliminate 0.20mm drills."""
    by_ref = {f.GetReference(): f for f in board.GetFootprints()}

    # 1. Strip F.Paste from hand-soldered SMD footprints
    for ref in ("U1", "U12", "U13"):
        fp = by_ref.get(ref)
        if fp is not None:
            _strip_all_fpaste(fp)

    # 2. U1 center thermal pad 41: replace 9x 0.20mm PTH holes with a single 2.5mm hand-solder PTH hole
    u1 = by_ref.get("U1")
    if u1 is not None:
        center_pos = None
        old_pths = []
        for p in list(u1.Pads()):
            if p.GetNumber() == "41":
                if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH:
                    old_pths.append(p)
                else:
                    center_pos = p.GetPosition()
        if len(old_pths) > 1 or (len(old_pths) == 1 and old_pths[0].GetDrillSize().x < pcbnew.FromMM(2.0)):
            if center_pos is None and old_pths:
                center_pos = old_pths[0].GetPosition()
            for p in old_pths:
                u1.Delete(p)
            if center_pos is not None:
                hp = pcbnew.PAD(u1)
                hp.SetNumber("41")
                hp.SetAttribute(pcbnew.PAD_ATTRIB_PTH)
                hp.SetShape(pcbnew.PAD_SHAPE_CIRCLE)
                hp.SetSize(pcbnew.VECTOR2I(pcbnew.FromMM(3.5), pcbnew.FromMM(3.5)))
                hp.SetDrillSize(pcbnew.VECTOR2I(pcbnew.FromMM(2.5), pcbnew.FromMM(2.5)))
                hp_lset = pcbnew.LSET.AllCuMask()
                hp_lset.AddLayer(pcbnew.F_Mask)
                hp_lset.AddLayer(pcbnew.B_Mask)
                hp.SetLayerSet(hp_lset)
                hp.SetPosition(center_pos)
                u1.Add(hp)

    # 3. U2, U3 PowerPAD (pad 9): tent thermal PTH vias on F.Mask/B.Mask & shrink F.Paste to 55% avoiding drill center
    for ref in ("U2", "U3"):
        fp = by_ref.get(ref)
        if fp is None:
            continue
        for p in list(fp.Pads()):
            seq = list(p.GetLayerSet().Seq())
            if seq == [pcbnew.F_Paste] and p.GetNumber() == "":
                p.SetSize(pcbnew.VECTOR2I(pcbnew.FromMM(0.75), pcbnew.FromMM(2.90)))
            elif p.GetNumber() == "9" and p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH:
                p.SetLayerSet(_lset_without(p.GetLayerSet(), (pcbnew.F_Mask, pcbnew.B_Mask)))

    # 4. U4 WSON-6 (pad 7): widen 0.20mm drills -> 0.30mm/0.55mm tented vias along pad 7's long axis
    u4 = by_ref.get("U4")
    if u4 is not None:
        fp_pos = u4.GetPosition()
        rot_rad = u4.GetOrientation().AsRadians()
        import math
        # Find pad 7 SMD copper dimensions to orient vias along its longer axis
        smd7 = next(
            (p for p in u4.Pads() if p.GetNumber() == "7" and p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD),
            None,
        )
        smd_w = pcbnew.ToMM(smd7.GetSize().x) if smd7 is not None else 1.00
        smd_h = pcbnew.ToMM(smd7.GetSize().y) if smd7 is not None else 1.60
        along_x = smd_w > smd_h
        offset = 0.45
        idx = 0
        for p in list(u4.Pads()):
            if p.GetNumber() == "7" and p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH:
                signed_off = offset if idx == 0 else -offset
                idx += 1
                lx = signed_off if along_x else 0.0
                ly = 0.0 if along_x else signed_off
                # KiCad Y-down CCW rotation by theta:
                # x' = lx*cos(theta) + ly*sin(theta)
                # y' = -lx*sin(theta) + ly*cos(theta)
                dx = round(lx * math.cos(rot_rad) + ly * math.sin(rot_rad), 4)
                dy = round(-lx * math.sin(rot_rad) + ly * math.cos(rot_rad), 4)
                p.SetDrillSize(pcbnew.VECTOR2I(pcbnew.FromMM(0.30), pcbnew.FromMM(0.30)))
                p.SetSize(pcbnew.VECTOR2I(pcbnew.FromMM(0.55), pcbnew.FromMM(0.55)))
                p.SetLayerSet(_lset_without(p.GetLayerSet(), (pcbnew.F_Mask, pcbnew.B_Mask)))
                p.SetPosition(pcbnew.VECTOR2I(fp_pos.x + pcbnew.FromMM(dx), fp_pos.y + pcbnew.FromMM(dy)))
            elif p.GetNumber() == "7" and list(p.GetLayerSet().Seq()) == [pcbnew.B_Cu]:
                p.SetSize(pcbnew.VECTOR2I(pcbnew.FromMM(0.60), pcbnew.FromMM(1.60)))

    # 5. U6..U11 (pad 15): shrink F.Paste windowpanes to ~55% (2.00 x 1.45mm each) to prevent paste overflow/wicking
    for ch in range(1, 7):
        fp = by_ref.get(f"U{5 + ch}")
        if fp is None:
            continue
        for p in list(fp.Pads()):
            if list(p.GetLayerSet().Seq()) == [pcbnew.F_Paste] and p.GetNumber() == "":
                p.SetSize(pcbnew.VECTOR2I(pcbnew.FromMM(2.00), pcbnew.FromMM(1.45)))


def sync_board(board: pcbnew.BOARD, comps: Dict[str, Dict[str, str]]) -> Tuple[int, int, int]:
    by_ref = {fp.GetReference(): fp for fp in board.GetFootprints()}
    removed = 0
    replaced = 0
    updated = 0
    canon_pad_counts: Dict[str, int] = {}

    for ref, fp in list(by_ref.items()):
        if ref not in comps:
            board.Delete(fp)
            removed += 1

    for ref, info in comps.items():
        fp_id = info["fp"]
        if fp_id not in canon_pad_counts:
            canon_fp = load_canonical_fp(fp_id)
            canon_pad_counts[fp_id] = len(canon_fp.Pads())
        cur = board.FindFootprintByReference(ref)
        cur_fp_id = cur.GetFPID().GetUniStringLibId() if cur is not None else None
        pad_mismatch = cur is not None and len(cur.Pads()) != canon_pad_counts[fp_id]
        dfm_modified = cur is not None and ref in ("U1", "U2", "U3", "U4", "U6", "U7", "U8", "U9", "U10", "U11", "U12", "U13")
        if cur is None or cur_fp_id != fp_id or pad_mismatch or dfm_modified:
            pos = cur.GetPosition() if cur is not None else pcbnew.VECTOR2I(0, 0)
            orient = cur.GetOrientation() if cur is not None else pcbnew.EDA_ANGLE(0, pcbnew.DEGREES_T)
            if cur is not None:
                board.Delete(cur)
            new_fp = load_canonical_fp(fp_id)
            new_fp.SetReference(ref)
            new_fp.SetValue(info["value"])
            new_fp.SetPosition(pos)
            new_fp.SetOrientation(orient)
            new_fp.SetPath(pcbnew.KIID_PATH(info["path"]))
            new_fp.SetSheetname(info["sheetname"])
            new_fp.SetSheetfile(info["sheetfile"])
            board.Add(new_fp)
            replaced += 1
        else:
            cur.SetValue(info["value"])
            cur.SetPath(pcbnew.KIID_PATH(info["path"]))
            cur.SetSheetname(info["sheetname"])
            cur.SetSheetfile(info["sheetfile"])
            updated += 1

    return removed, replaced, updated


def main() -> None:
    parser = argparse.ArgumentParser(description="Sync PCB footprints and/or apply DFM pad fixes.")
    parser.add_argument(
        "--dfm-pads",
        action="store_true",
        help="Apply DFM pad/paste/via fixes (run AFTER place_pcb.py, BEFORE route_pcb.py).",
    )
    args = parser.parse_args()

    board = pcbnew.LoadBoard(str(PCB_PATH))
    if args.dfm_pads:
        apply_dfm_pad_fixes(board)
        u4 = next((f for f in board.GetFootprints() if f.GetReference() == "U4"), None)
        if u4 is not None:
            u4_center = (pcbnew.ToMM(u4.GetPosition().x), pcbnew.ToMM(u4.GetPosition().y))
            p7_info = [
                (
                    p.GetAttribute(),
                    round(pcbnew.ToMM(p.GetPosition().x) - u4_center[0], 3),
                    round(pcbnew.ToMM(p.GetPosition().y) - u4_center[1], 3),
                    round(pcbnew.ToMM(p.GetSize().x), 2),
                    round(pcbnew.ToMM(p.GetSize().y), 2),
                )
                for p in u4.Pads()
                if p.GetNumber() == "7"
            ]
            print(f"U4 pad 7 (relative to {u4_center}): {p7_info}")
        board.Save(str(PCB_PATH))
        print(f"Applied DFM pad fixes to {PCB_PATH.name}")
    else:
        comps = parse_components(NET_PATH)
        removed, replaced, updated = sync_board(board, comps)
        board.Save(str(PCB_PATH))
        print(
            f"Synced canonical PCB footprints from {NET_PATH.name}: "
            f"removed={removed}, added/replaced={replaced}, updated={updated}"
        )


if __name__ == "__main__":
    main()
