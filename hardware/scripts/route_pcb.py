#!/usr/bin/env python3
"""Sync schematic netlist, pre-route 100A/30A/15A PROFET & RGBW copper, run FreeRouting, and fill 4-layer zones."""

from __future__ import annotations
import argparse
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Tuple

import pcbnew

HW_DIR = Path(__file__).resolve().parent.parent
PCB_PATH = HW_DIR / "switchbot.kicad_pcb"
NET_PATH = HW_DIR / "build" / "switchbot.net"
DSN_PATH = HW_DIR / "build" / "switchbot.dsn"
SES_PATH = HW_DIR / "build" / "switchbot.ses"
FREEROUTING_JAR = HW_DIR / "build" / "freerouting.jar"
JAVA_BIN = Path("/opt/homebrew/opt/openjdk/bin/java")
KICAD_CLI = Path("/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli")


def mm(val: float) -> int:
    return int(pcbnew.FromMM(val))


def parse_netlist(net_path: Path) -> Dict[str, List[Tuple[str, str]]]:
    txt = net_path.read_text(encoding="utf-8")
    nets: Dict[str, List[Tuple[str, str]]] = {}
    for m in re.finditer(r'\(net\s+\(code\s+"?\d+"?\)\s+\(name\s+"([^"]+)"\)(.*?)\)\s*(?=\(net\s+|\)\s*\))', txt, re.S):
        name = m.group(1)
        nodes = re.findall(r'\(node\s+\(ref\s+"([^"]+)"\)\s+\(pin\s+"([^"]+)"\)', m.group(2))
        nets[name] = nodes
    return nets


def sync_netlist(board: pcbnew.BOARD, net_path: Path) -> None:
    nets = parse_netlist(net_path)
    # Build (ref, pin) -> net_name map
    pad_to_net: Dict[Tuple[str, str], str] = {}
    pin_check: Dict[str, Dict[str, str]] = {}
    for nname, nodes in nets.items():
        for ref, pin in nodes:
            pad_to_net[(ref, pin)] = nname
            pin_check.setdefault(ref, {})[pin] = nname

    # Sanity assertions before touching PCB
    for ref, pm in pin_check.items():
        if len(pm) == 2 and len(set(pm.values())) == 1:
            raise RuntimeError(f"Schematic short detected on 2-pin {ref}: {pm}")
    if pin_check.get("J12", {}).get("2") == "GND":
        raise RuntimeError("CAN_BUS_L (J12 pin 2) is shorted to GND in netlist!")

    # Remove stale tracks/vias
    for tr in list(board.GetTracks()):
        board.Delete(tr)

    # Ensure every net from switchbot.net exists on the board
    net_objs: Dict[str, pcbnew.NETINFO_ITEM] = {
        str(name): ni for name, ni in board.GetNetsByName().items()
    }

    for nname in sorted(nets.keys()):
        if nname not in net_objs:
            ni = pcbnew.NETINFO_ITEM(board, nname)
            board.Add(ni)
            net_objs[nname] = ni

    # Re-assign every pad's net cleanly
    empty_net = net_objs.get("", pcbnew.NETINFO_ITEM(board, ""))
    assigned = 0
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        for pad in fp.Pads():
            pnum = pad.GetNumber()
            if not pnum:
                pad.SetNet(empty_net)
                continue
            target = pad_to_net.get((ref, pnum))
            if target is not None:
                pad.SetNet(net_objs[target])
                assigned += 1
            else:
                pad.SetNet(empty_net)

    # Re-sync zone net IDs by net name (in case net codes changed)
    for z in board.Zones():
        zname = z.GetNetname()
        if zname and zname in net_objs:
            z.SetNet(net_objs[zname])

    board.BuildListOfNets()
    print(f"Synced {len(nets)} nets ({assigned} pads) from {net_path.name}")


def add_track(
    board: pcbnew.BOARD,
    net: pcbnew.NETINFO_ITEM,
    layer: int,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    width_mm: float,
    locked: bool = True,
) -> pcbnew.PCB_TRACK:
    tr = pcbnew.PCB_TRACK(board)
    tr.SetLayer(layer)
    tr.SetNet(net)
    tr.SetStart(pcbnew.VECTOR2I(mm(x1), mm(y1)))
    tr.SetEnd(pcbnew.VECTOR2I(mm(x2), mm(y2)))
    tr.SetWidth(mm(width_mm))
    tr.SetLocked(locked)
    board.Add(tr)
    return tr


def add_via(
    board: pcbnew.BOARD,
    net: pcbnew.NETINFO_ITEM,
    x: float,
    y: float,
    dia_mm: float,
    drill_mm: float,
    locked: bool = True,
) -> pcbnew.PCB_VIA:
    via = pcbnew.PCB_VIA(board)
    via.SetViaType(pcbnew.VIATYPE_THROUGH)
    via.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
    via.SetNet(net)
    via.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
    via.SetWidth(mm(dia_mm))
    via.SetDrill(mm(drill_mm))
    via.SetLocked(locked)
    board.Add(via)
    return via


def preroute_high_current(board: pcbnew.BOARD) -> None:
    """Place locked thermal/current via arrays and 15A/30A/RGBW power copper trunks."""
    nets = board.GetNetsByName()
    net_12v = nets["+12V"]
    net_gnd = nets["GND"]

    def fp_xy(ref: str) -> Tuple[float, float]:
        pos = board.FindFootprintByReference(ref).GetPosition()
        return pcbnew.ToMM(pos.x), pcbnew.ToMM(pos.y)

    # 1. D1 (SMDJ24CA) 2x2 stitching vias inside pads 1 (+12V) & 2 (GND)
    d1x, d1y = fp_xy("D1")
    for dx in (-0.7, 0.7):
        for dy in (-0.4, 0.4):
            add_via(board, net_12v, d1x + dx, d1y + 3.4 + dy, 0.70, 0.35, locked=True)
            add_via(board, net_gnd, d1x + dx, d1y - 3.4 + dy, 0.70, 0.35, locked=True)

    # 2. CH1..CH6 (U6..U11 BTS7004-1EPP): +12V pad-15 via grid & 2.5mm B.Cu 15A trunks
    for ch in range(1, 7):
        uref = f"U{5 + ch}"
        jref = f"J{2 + ch}"
        ux, uy = fp_xy(uref)
        jx, jy = fp_xy(jref)
        out_net = nets[f"/8-CH PROFET Outputs/OUT_{ch}"]

        # 2x3 +12V via array inside pad 15 (2.65 x 4.0mm centered at ux, uy)
        for dx in (-0.55, 0.55):
            for dy in (-1.1, 0.0, 1.1):
                add_via(board, net_12v, ux + dx, uy + dy, 0.70, 0.35, locked=True)

        # F.Cu bridge: pins 8-9-10 (y=+1.95..+0.65) and 12-13-14 (y=-0.65..-1.95), avoiding NC pin 11
        px = ux + 2.85
        bus_x = px + 1.55
        add_track(board, out_net, pcbnew.F_Cu, px, uy + 1.95, px, uy + 0.65, 0.45)
        add_track(board, out_net, pcbnew.F_Cu, px, uy - 0.65, px, uy - 1.95, 0.45)
        add_track(board, out_net, pcbnew.F_Cu, px, uy + 1.30, bus_x, uy + 1.30, 0.60)
        add_track(board, out_net, pcbnew.F_Cu, px, uy - 1.30, bus_x, uy - 1.30, 0.60)
        add_track(board, out_net, pcbnew.F_Cu, bus_x, uy + 1.30, bus_x, 23.8, 0.85)

        # Dual 0.4/0.8mm via bridge at y=23.8, 24.8 -> 2.5mm B.Cu trunk to Jx.1
        add_via(board, out_net, bus_x, 23.8, 0.80, 0.40, locked=True)
        add_via(board, out_net, bus_x, 24.8, 0.80, 0.40, locked=True)
        add_track(board, out_net, pcbnew.B_Cu, bus_x, 24.8, bus_x, 23.8, 2.5)
        add_track(board, out_net, pcbnew.B_Cu, bus_x, 23.8, jx, 21.8, 2.5)
        add_track(board, out_net, pcbnew.B_Cu, jx, 21.8, jx, jy, 2.5)

    # 3. CH7..CH8 (U12..U13 BTS50015-1TAD): +12V tab via array & 4.0mm B.Cu 30A trunks
    for ch, uref, jref in [(7, "U12", "J9"), (8, "U13", "J10")]:
        ux, uy = fp_xy(uref)
        jx, jy = fp_xy(jref)
        out_net = nets[f"/8-CH PROFET Outputs/OUT_{ch}"]

        # 3x2 +12V via array inside large TO-263-7 tab (centered at ux, uy+1.5)
        for dx in (-2.2, 0.0, 2.2):
            for dy in (-1.6, 1.6):
                add_via(board, net_12v, ux + dx, uy + 1.5 + dy, 0.80, 0.40, locked=True)

        # Pins 5, 6, 7 are at ux - 1.27, ux - 2.54, ux - 3.81; y = uy - 7.65 (= 22.85)
        pin_y = uy - 7.65
        via_y = pin_y - 2.35  # y = 20.50, just past top of F.Cu pads (y=20.55)
        pxs = [ux - 3.81, ux - 2.54, ux - 1.27]
        add_track(board, out_net, pcbnew.F_Cu, pxs[0], pin_y - 1.2, pxs[2], pin_y - 1.2, 1.2)
        for px in pxs:
            add_track(board, out_net, pcbnew.F_Cu, px, pin_y, px, via_y, 0.70)
            add_via(board, out_net, px, via_y, 0.80, 0.40, locked=True)

        # Merge into 4.0mm B.Cu trunk to J9.1 / J10.1
        add_track(board, out_net, pcbnew.B_Cu, pxs[0], via_y, pxs[2], via_y, 1.6)
        add_track(board, out_net, pcbnew.B_Cu, pxs[1], via_y, jx, 14.5, 4.0)
        add_track(board, out_net, pcbnew.B_Cu, jx, 14.5, jx, jy, 4.0)

    # 4. 12V RGBW 10A feed: F3.2 (102.4, 71.58) -> around F3.1 -> J15.1 (113.0, 93.0) on B.Cu
    rgbw_12v = nets["/Jeep JK CAN-IHS & RGB Shows/V_12V_RGBW"]
    add_track(board, rgbw_12v, pcbnew.B_Cu, 102.4, 71.58, 107.0, 71.58, 2.0)
    add_track(board, rgbw_12v, pcbnew.B_Cu, 107.0, 71.58, 107.0, 87.0, 2.0)
    add_track(board, rgbw_12v, pcbnew.B_Cu, 107.0, 87.0, 113.0, 93.0, 2.0)

    print("Pre-routed and locked 100A/+12V stitching vias, CH1..CH8 output trunks, and 12V RGBW feed.")


def configure_zones_for_freerouting(board: pcbnew.BOARD) -> None:
    """Keep inner planes (In1.Cu GND, In2.Cu +12V/+3V3) for FreeRouting; strip outer F.Cu/B.Cu zones temporarily."""
    nets = board.GetNetsByName()
    for z in list(board.Zones()):
        if z.GetIsRuleArea():
            continue
        board.Delete(z)

    def make_zone(net_name: str, layer: int, pts: List[Tuple[float, float]], prio: int, clearance_mm: float, min_thick_mm: float, full_conn: bool = False) -> None:
        z = pcbnew.ZONE(board)
        z.SetLayer(layer)
        z.SetNet(nets[net_name])
        z.SetAssignedPriority(prio)
        z.SetLocalClearance(mm(clearance_mm))
        z.SetMinThickness(mm(min_thick_mm))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL if full_conn else pcbnew.ZONE_CONNECTION_THERMAL)
        z.SetThermalReliefGap(mm(0.4))
        z.SetThermalReliefSpokeWidth(mm(0.4))
        poly = z.Outline()
        poly.NewOutline()
        for x, y in pts:
            poly.Append(mm(x), mm(y))
        board.Add(z)

    # Solid unbroken GND plane on In1.Cu + full pad connection for low-inductance via return
    make_zone("GND", pcbnew.In1_Cu, [(1.0, 1.0), (149.0, 1.0), (149.0, 99.0), (1.0, 99.0)], prio=0, clearance_mm=0.22, min_thick_mm=0.22, full_conn=True)
    # In2.Cu +12V top high-current plane & +3V3 digital core island
    make_zone("+12V", pcbnew.In2_Cu, [(2.0, 2.0), (148.0, 2.0), (148.0, 48.0), (2.0, 48.0)], prio=1, clearance_mm=0.28, min_thick_mm=0.35, full_conn=True)
    make_zone("+3V3", pcbnew.In2_Cu, [(44.0, 49.0), (136.0, 49.0), (136.0, 89.0), (44.0, 89.0)], prio=1, clearance_mm=0.22, min_thick_mm=0.25, full_conn=True)


def post_ses_cleanup(board: pcbnew.BOARD) -> None:
    """Fix post-SES clearances, connect U2/U3 thermal pads solidly, and bridge split +3V3 island."""
    nets = board.GetNetsByName()

    # 1. HTSOP-8 PowerPAD vias (U2.9, U3.9) connect solidly to F.Cu/B.Cu GND copper (eliminates starved_thermal)
    for ref in ("U2", "U3"):
        fp = board.FindFootprintByReference(ref)
        for pad in fp.Pads():
            if pad.GetNumber() == "9":
                pad.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)

    # 2. Delete redundant FreeRouting In1.Cu +12V stub near (68.0, 31.0) causing clearance vs Net-(LED37-K)
    removed_12v = 0
    for tr in list(board.GetTracks()):
        if tr.Type() == pcbnew.PCB_TRACE_T and tr.GetNetname() == "+12V" and tr.GetLayer() == pcbnew.In1_Cu:
            s, e = tr.GetStart(), tr.GetEnd()
            sx, sy = pcbnew.ToMM(s.x), pcbnew.ToMM(s.y)
            ex, ey = pcbnew.ToMM(e.x), pcbnew.ToMM(e.y)
            if 67.3 <= min(sx, ex) and max(sx, ex) <= 68.3 and 28.9 <= min(sy, ey) and max(sy, ey) <= 31.3:
                board.Delete(tr)
                removed_12v += 1

    # 3. Bridge disconnected +3V3 vias cleanly on B.Cu:
    #    a) (91.655, 51.230) -> (95.155, 51.230) stepping north around Net-(U1-EN) via at (93.305, 51.230)
    add_track(board, nets["+3V3"], pcbnew.B_Cu, 91.655, 51.230, 92.250, 50.100, 0.30, locked=True)
    add_track(board, nets["+3V3"], pcbnew.B_Cu, 92.250, 50.100, 94.300, 50.100, 0.30, locked=True)
    add_track(board, nets["+3V3"], pcbnew.B_Cu, 94.300, 50.100, 95.155, 51.230, 0.30, locked=True)
    #    b) Connect isolated In2.Cu +3V3 island via (47.99, 83.15) to main +3V3 net via (47.44, 85.50)
    add_track(board, nets["+3V3"], pcbnew.B_Cu, 47.990, 83.150, 48.950, 84.110, 0.30, locked=True)
    add_track(board, nets["+3V3"], pcbnew.B_Cu, 48.950, 84.110, 48.950, 85.500, 0.30, locked=True)
    add_track(board, nets["+3V3"], pcbnew.B_Cu, 48.950, 85.500, 47.440, 85.500, 0.30, locked=True)
    print(f"Post-SES cleanup: U2.9/U3.9 full GND connect, removed {removed_12v} In1.Cu +12V stub segs, bridged +3V3.")


def add_outer_copper_pours_and_fill(board: pcbnew.BOARD) -> None:
    """Add outer F.Cu GND, B.Cu GND, and high-current 2oz B.Cu +12V bus bar, then fill all zones."""
    nets = board.GetNetsByName()

    def make_zone(net_name: str, layer: int, pts: List[Tuple[float, float]], prio: int, clearance_mm: float, min_thick_mm: float, full_conn: bool = False) -> None:
        z = pcbnew.ZONE(board)
        z.SetLayer(layer)
        z.SetNet(nets[net_name])
        z.SetAssignedPriority(prio)
        z.SetLocalClearance(mm(clearance_mm))
        z.SetMinThickness(mm(min_thick_mm))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL if full_conn else pcbnew.ZONE_CONNECTION_THERMAL)
        z.SetThermalReliefGap(mm(0.4))
        z.SetThermalReliefSpokeWidth(mm(0.45))
        poly = z.Outline()
        poly.NewOutline()
        for x, y in pts:
            poly.Append(mm(x), mm(y))
        board.Add(z)

    full_board = [(1.0, 1.0), (149.0, 1.0), (149.0, 99.0), (1.0, 99.0)]
    make_zone("GND", pcbnew.F_Cu, full_board, prio=0, clearance_mm=0.25, min_thick_mm=0.25, full_conn=False)
    make_zone("GND", pcbnew.B_Cu, full_board, prio=0, clearance_mm=0.25, min_thick_mm=0.25, full_conn=False)

    # 2oz B.Cu +12V high-current bus bar linking J1 (16,15), D1 (29,23), and U6..U13 thermal vias (y=26.6..36.5)
    # Clears J2 M6 GND stud (16,31) and CH1..CH8 B.Cu output trunks above y=26.4.
    bus_bar_pts = [
        (7.0, 6.0),
        (24.5, 6.0),
        (24.5, 24.0),
        (33.0, 24.0),
        (33.0, 26.4),
        (144.0, 26.4),
        (144.0, 36.5),
        (24.5, 36.5),
        (24.5, 23.0),
        (7.0, 23.0),
    ]
    make_zone("+12V", pcbnew.B_Cu, bus_bar_pts, prio=2, clearance_mm=0.30, min_thick_mm=0.40, full_conn=True)

    # Also stitch J1 +12V and J2 GND with solid connection on In1.Cu/In2.Cu already set full_conn=True
    filler = pcbnew.ZONE_FILLER(board)
    ok = filler.Fill(board.Zones())
    if not ok:
        raise RuntimeError("pcbnew.ZONE_FILLER.Fill failed!")
    print("Filled all 4-layer copper zones (including 2oz B.Cu +12V bus bar).")


def run_freerouting(dsn_path: Path, ses_path: Path, passes: int = 25) -> None:
    if not FREEROUTING_JAR.exists():
        raise FileNotFoundError(f"FreeRouting jar not found at {FREEROUTING_JAR}")
    if ses_path.exists():
        ses_path.unlink()
    env = os.environ.copy()
    cmd = [
        str(JAVA_BIN),
        "-Djava.awt.headless=true",
        "-Duser.home=/tmp",
        "-jar",
        str(FREEROUTING_JAR),
        "--gui.enabled=false",
        "-de",
        str(dsn_path),
        "-do",
        str(ses_path),
        "-mp",
        str(passes),
        "-mt",
        "4",
    ]
    print("Running FreeRouting:", " ".join(cmd))
    res = subprocess.run(cmd, env=env, text=True, capture_output=True, timeout=600)
    if res.returncode != 0 or not ses_path.exists():
        print("FreeRouting STDOUT:\n", res.stdout[-3000:])
        print("FreeRouting STDERR:\n", res.stderr[-3000:])
        raise RuntimeError(f"FreeRouting failed with exit code {res.returncode}")
    # Print summary tail
    for line in res.stdout.splitlines()[-25:]:
        print("  [FR]", line)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--precheck-only", action="store_true", help="Sync netlist, pre-route copper, and save before FreeRouting")
    parser.add_argument("--import-only", action="store_true", help="Import existing switchbot.ses, restore outer pours, and fill zones")
    parser.add_argument("--passes", type=int, default=25, help="FreeRouting autoroute passes")
    args = parser.parse_args()

    board = pcbnew.LoadBoard(str(PCB_PATH))
    sync_netlist(board, NET_PATH)
    preroute_high_current(board)
    configure_zones_for_freerouting(board)

    if args.precheck_only:
        board.Save(str(PCB_PATH))
        print(f"Saved pre-routed board to {PCB_PATH} (--precheck-only).")
        return

    if not args.import_only:
        if not pcbnew.ExportSpecctraDSN(board, str(DSN_PATH)):
            raise RuntimeError(f"ExportSpecctraDSN failed for {DSN_PATH}")
        print(f"Exported Specctra DSN: {DSN_PATH}")
        run_freerouting(DSN_PATH, SES_PATH, passes=args.passes)
    else:
        if not SES_PATH.exists():
            raise FileNotFoundError(f"Missing {SES_PATH} for --import-only")

    if not pcbnew.ImportSpecctraSES(board, str(SES_PATH)):
        raise RuntimeError(f"ImportSpecctraSES failed for {SES_PATH}")
    print(f"Imported FreeRouting SES: {SES_PATH}")

    post_ses_cleanup(board)
    add_outer_copper_pours_and_fill(board)
    board.Save(str(PCB_PATH))
    print(f"Saved fully routed 4-layer PCB to {PCB_PATH}")


if __name__ == "__main__":
    main()
