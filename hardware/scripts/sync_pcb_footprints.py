#!/usr/bin/env python3
"""Sync footprints, values, and hierarchical paths on switchbot.kicad_pcb from build/switchbot.net."""

from __future__ import annotations
import re
from pathlib import Path
from typing import Dict, Tuple

import pcbnew

HW_DIR = Path(__file__).resolve().parent.parent
PCB_PATH = HW_DIR / "switchbot.kicad_pcb"
NET_PATH = HW_DIR / "build" / "switchbot.net"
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
    lib_dir = KICAD_FP_ROOT / f"{lib}.pretty"
    if not lib_dir.exists():
        raise FileNotFoundError(f"Missing KiCad footprint library: {lib_dir}")
    fp = pcbnew.FootprintLoad(str(lib_dir), name)
    if fp is None:
        raise RuntimeError(f"Failed to load footprint {fp_id} from {lib_dir}")
    fp.SetFPID(pcbnew.LIB_ID(lib, name))
    return fp


def sync_board(board: pcbnew.BOARD, comps: Dict[str, Dict[str, str]]) -> Tuple[int, int, int]:
    by_ref = {fp.GetReference(): fp for fp in board.GetFootprints()}
    removed = 0
    replaced = 0
    updated = 0

    for ref, fp in list(by_ref.items()):
        if ref.startswith("H") and ref[1:].isdigit():
            continue
        if ref not in comps:
            board.Delete(fp)
            removed += 1

    for ref, info in comps.items():
        cur = board.FindFootprintByReference(ref)
        cur_fp_id = cur.GetFPID().GetUniStringLibId() if cur is not None else None
        if cur is None or cur_fp_id != info["fp"]:
            pos = cur.GetPosition() if cur is not None else pcbnew.VECTOR2I(0, 0)
            orient = cur.GetOrientation() if cur is not None else pcbnew.EDA_ANGLE(0, pcbnew.DEGREES_T)
            if cur is not None:
                board.Delete(cur)
            new_fp = load_canonical_fp(info["fp"])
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
    comps = parse_components(NET_PATH)
    board = pcbnew.LoadBoard(str(PCB_PATH))
    removed, replaced, updated = sync_board(board, comps)
    board.Save(str(PCB_PATH))
    print(f"Synced PCB footprints from {NET_PATH.name}: removed={removed}, added/replaced={replaced}, updated={updated}")


if __name__ == "__main__":
    main()
