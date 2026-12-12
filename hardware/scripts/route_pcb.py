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

    # 1. D1 (SMDJ24CA) 2x2 stitching vias strictly outside pads 1 (+12V) & 2 (GND) via 2.5mm F.Cu tabs
    d1x, d1y = fp_xy("D1")
    add_track(board, net_12v, pcbnew.F_Cu, d1x, d1y + 3.40, d1x, d1y + 6.00, 2.50)
    add_track(board, net_gnd, pcbnew.F_Cu, d1x, d1y - 3.40, d1x, d1y - 6.00, 2.50)
    for dx in (-0.75, 0.75):
        for dy in (5.20, 6.00):
            add_via(board, net_12v, d1x + dx, d1y + dy, 0.70, 0.35, locked=True)
            add_via(board, net_gnd, d1x + dx, d1y - dy, 0.70, 0.35, locked=True)

    # 2. CH1..CH6 (U6..U11 BTS7004-1EPP): 1x5 +12V pad-15 center vias, F.Cu+B.Cu parallel 15A trunks & 12x OUT vias
    for ch in range(1, 7):
        uref = f"U{5 + ch}"
        jref = f"J{2 + ch}"
        ux, uy = fp_xy(uref)
        jx, jy = fp_xy(jref)
        out_net = nets[f"/8-CH PROFET Outputs/OUT_{ch}"]

        # 1x5 = 5 centerline +12V thermal/power vias inside pad 15 (strictly clear of flanking F.Paste strips at |dx|>=0.45mm)
        for dy in (-1.48, -0.74, 0.0, 0.74, 1.48):
            add_via(board, net_12v, ux, uy + dy, 0.60, 0.30, locked=True)

        # F.Cu bridge: pins 8-10 (y=+1.95..+0.65) & 12-14 (y=-0.65..-1.95), clearing NC pin 11 right edge (ux+3.51)
        px = ux + 2.85
        bus_x = ux + 4.75  # 2.0mm track left edge at ux+3.75 -> 0.24mm clear of NC pin 11
        add_track(board, out_net, pcbnew.F_Cu, px, uy + 1.95, px, uy + 0.65, 0.45)
        add_track(board, out_net, pcbnew.F_Cu, px, uy - 0.65, px, uy - 1.95, 0.45)
        add_track(board, out_net, pcbnew.F_Cu, px, uy + 1.30, bus_x, uy + 1.30, 1.20)
        add_track(board, out_net, pcbnew.F_Cu, px, uy - 1.30, bus_x, uy - 1.30, 1.20)
        # Split F.Cu 2.0mm trunk at each via row and stitch horizontally so every via connects at an exact node
        vy_rows = (19.4, 18.4, 17.4, 16.4, 15.4)
        add_track(board, out_net, pcbnew.F_Cu, bus_x, uy + 1.30, bus_x, 19.4, 2.0)
        for r_i in range(len(vy_rows) - 1):
            add_track(board, out_net, pcbnew.F_Cu, bus_x, vy_rows[r_i], bus_x, vy_rows[r_i + 1], 2.0)
        add_track(board, out_net, pcbnew.F_Cu, bus_x, 15.4, bus_x, 14.5, 2.0)
        add_track(board, out_net, pcbnew.F_Cu, bus_x, 14.5, jx, 12.2, 2.5)
        add_track(board, out_net, pcbnew.F_Cu, jx, 12.2, jx, jy, 2.5)

        # 12x 0.80/0.40mm via farm stitching F.Cu and 3.0mm B.Cu trunk
        for vy in vy_rows:
            add_via(board, out_net, bus_x - 0.50, vy, 0.80, 0.40, locked=True)
            add_via(board, out_net, bus_x + 0.50, vy, 0.80, 0.40, locked=True)
            add_track(board, out_net, pcbnew.F_Cu, bus_x - 0.50, vy, bus_x, vy, 0.80)
            add_track(board, out_net, pcbnew.F_Cu, bus_x, vy, bus_x + 0.50, vy, 0.80)
        for vy in (12.0, 11.0):
            add_via(board, out_net, jx, vy, 0.80, 0.40, locked=True)
        add_track(board, out_net, pcbnew.B_Cu, bus_x, 19.4, bus_x, 15.4, 3.0)
        add_track(board, out_net, pcbnew.B_Cu, bus_x, 15.4, jx, 12.2, 3.0)
        add_track(board, out_net, pcbnew.B_Cu, jx, 12.2, jx, jy, 3.0)

    # 3. CH7..CH8 (U12..U13 BTS50015-1TAD): 25x +12V tab vias, 18x OUT vias, F.Cu+B.Cu 30A trunks
    for ch, uref, jref in [(7, "U12", "J9"), (8, "U13", "J10")]:
        ux, uy = fp_xy(uref)
        jx, jy = fp_xy(jref)
        out_net = nets[f"/8-CH PROFET Outputs/OUT_{ch}"]

        # 5x5 = 25 +12V via array inside TO-263-7 tab (9.4 x 10.8mm centered at ux, uy+1.5=30.0)
        for dx in (-3.4, -1.7, 0.0, 1.7, 3.4):
            for dy in (-3.8, -1.9, 0.0, 1.9, 3.8):
                add_via(board, net_12v, ux + dx, uy + 1.5 + dy, 0.80, 0.40, locked=True)

        # Pins 5, 6, 7 are at ux - 3.81, ux - 2.54, ux - 1.27; y = uy - 7.65 = 20.85
        pin_y = uy - 7.65
        for px in (ux - 3.81, ux - 2.54, ux - 1.27):
            add_track(board, out_net, pcbnew.F_Cu, px, pin_y, px, 18.4, 0.70)
        # 12x OUT vias placed at y=18.4..20.2 (>=0.55mm clear of LED57/58 pads at y=16.8)
        for vx in (ux - 3.81, ux - 2.95, ux - 2.10, ux - 1.27):
            for vy in (18.4, 19.3, 20.2):
                add_via(board, out_net, vx, vy, 0.80, 0.40, locked=True)
        for vx in (jx - 0.55, jx + 0.55):
            for vy in (11.2, 12.1, 13.0):
                add_via(board, out_net, vx, vy, 0.80, 0.40, locked=True)

        # 4.5mm B.Cu 30A trunk from 12-via array -> 6-via array at J9.1/J10.1 + node-split F.Cu entry at J9.1/J10.1 (clear of LED37/38)
        cx_out = ux - 2.54
        elbow_y = 14.2
        j_vy_rows = (13.0, 12.1, 11.2)
        add_track(board, out_net, pcbnew.F_Cu, jx, 12.8, jx, 13.0, 2.5)
        for r_i in range(len(j_vy_rows) - 1):
            add_track(board, out_net, pcbnew.F_Cu, jx, j_vy_rows[r_i], jx, j_vy_rows[r_i + 1], 2.5)
        add_track(board, out_net, pcbnew.F_Cu, jx, 11.2, jx, jy, 2.5)
        for vy in j_vy_rows:
            add_track(board, out_net, pcbnew.F_Cu, jx - 0.55, vy, jx, vy, 0.80)
            add_track(board, out_net, pcbnew.F_Cu, jx, vy, jx + 0.55, vy, 0.80)
            add_track(board, out_net, pcbnew.B_Cu, jx - 0.55, vy, jx, vy, 0.80)
            add_track(board, out_net, pcbnew.B_Cu, jx, vy, jx + 0.55, vy, 0.80)
        add_track(board, out_net, pcbnew.B_Cu, cx_out, 18.8, jx, elbow_y, 4.5)
        add_track(board, out_net, pcbnew.B_Cu, jx, elbow_y, jx, jy, 4.5)

    # 4. 12V RGBW 10A feed: F3.2 -> J15.1 on B.Cu (dynamically read from pad coordinates)
    rgbw_12v = nets["/Jeep JK CAN-IHS & RGB Shows/V_12V_RGBW"]
    f3_fp = board.FindFootprintByReference("F3")
    j15_fp = board.FindFootprintByReference("J15")
    f3_out_pts = sorted(
        [(pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y))
         for p in f3_fp.Pads() if p.GetNumber() == "2"],
        key=lambda pt: (pt[1], pt[0]),
    )
    j15_p1 = next(p for p in j15_fp.Pads() if p.GetNumber() == "1")
    j15_x, j15_y = pcbnew.ToMM(j15_p1.GetPosition().x), pcbnew.ToMM(j15_p1.GetPosition().y)
    if len(f3_out_pts) >= 2:
        add_track(board, rgbw_12v, pcbnew.B_Cu, f3_out_pts[0][0], f3_out_pts[0][1], f3_out_pts[-1][0], f3_out_pts[-1][1], 2.0)
    fx, fy = f3_out_pts[0]
    if abs(fy - j15_y) < 0.05:
        add_track(board, rgbw_12v, pcbnew.B_Cu, fx, fy, j15_x, j15_y, 2.5)
    else:
        jog_x = fx + abs(j15_y - fy)
        add_track(board, rgbw_12v, pcbnew.B_Cu, fx, fy, jog_x, j15_y, 2.5)
        add_track(board, rgbw_12v, pcbnew.B_Cu, jog_x, j15_y, j15_x, j15_y, 2.5)

    # 5. F3.1 (+12V) 10A feed on B.Cu (1oz + B.Mask tinning; 2.5mm straight up open x=94.8 aisle into B.Cu +12V bus bar)
    f3_in_pts = sorted(
        [(pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y))
         for p in f3_fp.Pads() if p.GetNumber() == "1"],
        key=lambda pt: (pt[1], pt[0]),
    )
    if len(f3_in_pts) >= 2:
        add_track(board, net_12v, pcbnew.B_Cu, f3_in_pts[0][0], f3_in_pts[0][1], f3_in_pts[-1][0], f3_in_pts[-1][1], 2.0)
    fx_in, fy_in = f3_in_pts[0]
    aisle_x = 94.8
    turn_y = fy_in - abs(fx_in - aisle_x)
    add_track(board, net_12v, pcbnew.B_Cu, fx_in, fy_in, aisle_x, turn_y, 2.5)
    add_track(board, net_12v, pcbnew.B_Cu, aisle_x, turn_y, aisle_x, 30.0, 2.5)

    # 6. RGBW R/G/B/W drains: Q1..Q4 drain F.Cu (1.2mm) -> 3x 0.80/0.40 vias -> 2.0mm B.Cu trunks -> J15.2..5
    j15_pad_x = {p.GetNumber(): pcbnew.ToMM(p.GetPosition().x) for p in j15_fp.Pads()}
    for qref, net_name, jpad in (
        ("Q1", "/Jeep JK CAN-IHS & RGB Shows/RGBW_R_N", "2"),
        ("Q2", "/Jeep JK CAN-IHS & RGB Shows/RGBW_G_N", "3"),
        ("Q3", "/Jeep JK CAN-IHS & RGB Shows/RGBW_B_N", "4"),
        ("Q4", "/Jeep JK CAN-IHS & RGB Shows/RGBW_W_N", "5"),
    ):
        dnet = nets[net_name]
        qx, qy = fp_xy(qref)
        dx = qx + 2.50
        jx_pin = j15_pad_x[jpad]
        add_track(board, dnet, pcbnew.F_Cu, dx, qy - 1.90, dx, qy + 2.80, 1.2)
        # 3x horizontal vias strictly outside Q1..Q4 SMD pads (y_max=qy+2.36) and clear of J15 body
        vy0 = round(qy + 2.80, 2)
        add_via(board, dnet, dx, vy0, 0.80, 0.40, locked=True)
        add_via(board, dnet, round(dx - 0.90, 2), vy0, 0.80, 0.40, locked=True)
        add_via(board, dnet, round(dx - 1.80, 2), vy0, 0.80, 0.40, locked=True)
        add_track(board, dnet, pcbnew.F_Cu, round(dx - 1.80, 2), vy0, dx, vy0, 0.80)
        add_track(board, dnet, pcbnew.B_Cu, round(dx - 1.80, 2), vy0, dx, vy0, 1.0)
        diag_y = j15_y - abs(jx_pin - dx)
        if diag_y > vy0 + 0.05:
            add_track(board, dnet, pcbnew.B_Cu, dx, vy0, dx, diag_y, 2.0)
            add_track(board, dnet, pcbnew.B_Cu, dx, diag_y, jx_pin, j15_y, 2.0)
        else:
            add_track(board, dnet, pcbnew.B_Cu, dx, vy0, jx_pin, j15_y, 2.0)

    # 7. Q1..Q4 Source (GND) 2x2 stitched 0.70/0.35mm vias
    net_gnd = nets["GND"]
    for qref in ("Q1", "Q2", "Q3", "Q4"):
        qx, qy = fp_xy(qref)
        sx = qx - 2.50
        add_track(board, net_gnd, pcbnew.F_Cu, sx, qy - 1.90, sx, qy + 0.63, 0.90)
        for vx in (qx - 0.50, qx + 0.50):
            for vy in (qy - 1.25, qy + 0.15):
                add_via(board, net_gnd, vx, vy, 0.70, 0.35, locked=True)
                add_track(board, net_gnd, pcbnew.F_Cu, sx, vy, vx, vy, 0.80)

    # 8. +3V3 Spine: U26 (LM66200) -> In2.Cu plane, and C26..C28 -> U1.2 (0.60mm F.Cu + dual vias into In2.Cu)
    u1_fp = board.FindFootprintByReference("U1")
    u1_p2 = next(p for p in u1_fp.Pads() if p.GetNumber() == "2")
    p2x, p2y = pcbnew.ToMM(u1_p2.GetPosition().x), pcbnew.ToMM(u1_p2.GetPosition().y)
    net_3v3 = nets["+3V3"]

    c_v33_pts = []
    for cref in ("C26", "C27", "C28"):
        cfp = board.FindFootprintByReference(cref)
        cp = next(p for p in cfp.Pads() if p.GetNetname() == "+3V3")
        c_v33_pts.append((pcbnew.ToMM(cp.GetPosition().x), pcbnew.ToMM(cp.GetPosition().y)))
    c_v33_pts.sort()
    bus_y = 48.20
    for cx, cy in c_v33_pts:
        add_track(board, net_3v3, pcbnew.F_Cu, cx, cy, cx, bus_y, 0.60)
    bus_x0 = min(p2x, c_v33_pts[0][0])
    bus_x1 = max(p2x, c_v33_pts[-1][0])
    add_track(board, net_3v3, pcbnew.F_Cu, bus_x0, bus_y, bus_x1, bus_y, 0.60)
    add_track(board, net_3v3, pcbnew.F_Cu, p2x, bus_y, p2x, p2y, 0.60)
    add_via(board, net_3v3, 137.6, bus_y, 0.60, 0.30, locked=True)
    add_via(board, net_3v3, p2x, bus_y, 0.60, 0.30, locked=True)

    # U26 (LM66200) VOUT (+3V3 pins 2 & 7), VIN1 (V_3V3_BUCK pin 3), VIN2 (V_3V3_USB pin 6) wide feeds
    u26_fp = board.FindFootprintByReference("U26")
    u26_pads = {p.GetNumber(): (pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y)) for p in u26_fp.Pads()}
    p2_x, p2_y = u26_pads["2"]
    p7_x, p7_y = u26_pads["7"]
    # Bridge VOUT pins 2 <-> 7 across body + exit orthogonally up through U26 center gap to (17.6, 61.8) via
    u26_cx = round((p2_x + p7_x) / 2.0, 2)
    add_track(board, net_3v3, pcbnew.F_Cu, p2_x, p2_y, p7_x, p7_y, 0.25)
    add_track(board, net_3v3, pcbnew.F_Cu, u26_cx, p2_y, u26_cx, 61.8, 0.25)
    add_via(board, net_3v3, u26_cx, 61.8, 0.60, 0.30, locked=True)

    # C10 post-ORing +3V3 local via directly into In2.Cu +3V3 plane
    c10_fp = board.FindFootprintByReference("C10")
    c10_p = next(p for p in c10_fp.Pads() if p.GetNetname() == "+3V3")
    c10x, c10y = pcbnew.ToMM(c10_p.GetPosition().x), pcbnew.ToMM(c10_p.GetPosition().y)
    add_track(board, net_3v3, pcbnew.F_Cu, c10x, c10y, c10x, 52.8, 0.60)
    add_via(board, net_3v3, c10x, 52.8, 0.60, 0.30, locked=True)

    net_buck_3v3 = next(p.GetNet() for p in u26_fp.Pads() if p.GetNumber() == "3")
    p3_x, p3_y = u26_pads["3"]
    add_track(board, net_buck_3v3, pcbnew.F_Cu, p3_x, p3_y, 16.1, p3_y, 0.25)
    add_track(board, net_buck_3v3, pcbnew.F_Cu, 16.1, p3_y, 15.7, 63.1, 0.25)
    add_via(board, net_buck_3v3, 15.7, 63.1, 0.60, 0.30, locked=True)
    # 0.60mm B.Cu trunk from C8 V_3V3_BUCK output cap -> via at (15.7, 63.1)
    c8_fp = board.FindFootprintByReference("C8")
    c8_p = next(p for p in c8_fp.Pads() if p.GetNetname() == net_buck_3v3.GetNetname())
    c8x, c8y = pcbnew.ToMM(c8_p.GetPosition().x), pcbnew.ToMM(c8_p.GetPosition().y)
    add_via(board, net_buck_3v3, c8x, 52.8, 0.60, 0.30, locked=True)
    add_track(board, net_buck_3v3, pcbnew.F_Cu, c8x, c8y, c8x, 52.8, 0.60)
    add_track(board, net_buck_3v3, pcbnew.B_Cu, c8x, 52.8, 15.7, 52.8, 0.60)
    add_track(board, net_buck_3v3, pcbnew.B_Cu, 15.7, 52.8, 15.7, 63.1, 0.60)

    net_usb_3v3 = next(p.GetNet() for p in u26_fp.Pads() if p.GetNumber() == "6")
    p6_x, p6_y = u26_pads["6"]
    u5_fp = board.FindFootprintByReference("U5")
    u5_p5 = next(p for p in u5_fp.Pads() if p.GetNumber() == "5")
    u5x, u5y = pcbnew.ToMM(u5_p5.GetPosition().x), pcbnew.ToMM(u5_p5.GetPosition().y)
    add_track(board, net_usb_3v3, pcbnew.F_Cu, u5x, u5y, 19.9, u5y, 0.60)
    add_track(board, net_usb_3v3, pcbnew.F_Cu, 19.9, u5y, 19.9, p6_y, 0.60)
    add_track(board, net_usb_3v3, pcbnew.F_Cu, 19.9, p6_y, p6_x, p6_y, 0.25)

    # 9. Logic input series link F1.2 -> D31.2 (Net-(D31-A)) >=1.2mm to handle F1 2.2-2.8A PTC trip threshold
    f1_fp = board.FindFootprintByReference("F1")
    d31_fp = board.FindFootprintByReference("D31")
    f1_p2 = next(p for p in f1_fp.Pads() if p.GetNumber() == "2")
    d31_p2 = next(p for p in d31_fp.Pads() if p.GetNumber() == "2")
    f1x, f1y = pcbnew.ToMM(f1_p2.GetPosition().x), pcbnew.ToMM(f1_p2.GetPosition().y)
    d31x, d31y = pcbnew.ToMM(d31_p2.GetPosition().x), pcbnew.ToMM(d31_p2.GetPosition().y)
    net_d31_a = nets["Net-(D31-A)"]
    add_track(board, net_d31_a, pcbnew.F_Cu, f1x, f1y, d31x - 0.20, f1y, 1.20)
    add_track(board, net_d31_a, pcbnew.F_Cu, d31x - 0.20, f1y, d31x, d31y, 1.20)

    # U4 (TPS7B8150 WSON-6) external GND thermal via strictly outside Pad 7 (39.40, 40.85 -> 42.20)
    u4_x, u4_y = fp_xy("U4")
    add_track(board, net_gnd, pcbnew.F_Cu, u4_x, u4_y, u4_x, u4_y - 1.35, 0.80)
    add_via(board, net_gnd, u4_x, u4_y - 1.35, 0.60, 0.30, locked=True)

    # 10. Pre-fanout status LEDs LED29/LED47..50 along y=45.80 so FreeRouting needs 0 vias in the y=42.3..44.95 silkscreen strip
    led29_p1 = next(p for p in board.FindFootprintByReference("LED29").Pads() if p.GetNumber() == "1")
    l29x, l29y = pcbnew.ToMM(led29_p1.GetPosition().x), pcbnew.ToMM(led29_p1.GetPosition().y)
    add_track(board, net_gnd, pcbnew.F_Cu, l29x, l29y, 93.00, l29y, 0.25)
    add_via(board, net_gnd, 93.00, l29y, 0.55, 0.25, locked=True)
    for lref, vx in (("LED47", 103.00), ("LED48", 108.00), ("LED49", 113.00), ("LED50", 118.00)):
        lp2 = next(p for p in board.FindFootprintByReference(lref).Pads() if p.GetNumber() == "2")
        lx, ly = pcbnew.ToMM(lp2.GetPosition().x), pcbnew.ToMM(lp2.GetPosition().y)
        add_track(board, net_3v3, pcbnew.F_Cu, lx, ly, vx, ly, 0.25)
        add_via(board, net_3v3, vx, ly, 0.55, 0.25, locked=True)

    print("Pre-routed and locked 100A/+12V, CH1..CH8, 12V RGBW trunks, F1->D31, status LED fanouts, and +3V3/LM66200 power spine.")


def configure_zones_for_freerouting(board: pcbnew.BOARD) -> None:
    """Keep inner planes (In1.Cu GND, In2.Cu +12V/+3V3) and add temporary wire_keepout rule areas to protect planes & B.Cu bus bar."""
    nets = board.GetNetsByName()
    for z in list(board.Zones()):
        board.Delete(z)

    def make_zone(net_name: str, layer: int, pts: List[Tuple[float, float]], prio: int, clearance_mm: float, min_thick_mm: float, full_conn: bool = False) -> None:
        z = pcbnew.ZONE(board)
        z.SetLayer(layer)
        z.SetNet(nets[net_name])
        z.SetAssignedPriority(prio)
        z.SetLocalClearance(mm(clearance_mm))
        z.SetMinThickness(mm(min_thick_mm))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL if full_conn else pcbnew.ZONE_CONNECTION_THERMAL)
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        z.SetThermalReliefGap(mm(0.20))
        z.SetThermalReliefSpokeWidth(mm(0.22))
        poly = z.Outline()
        poly.NewOutline()
        for x, y in pts:
            poly.Append(mm(x), mm(y))
        board.Add(z)

    def make_wire_keepout(layer: int, pts: List[Tuple[float, float]]) -> None:
        z = pcbnew.ZONE(board)
        z.SetIsRuleArea(True)
        ls = pcbnew.LSET()
        ls.AddLayer(layer)
        z.SetLayerSet(ls)
        z.SetDoNotAllowTracks(True)
        z.SetDoNotAllowVias(False)
        z.SetDoNotAllowPads(False)
        z.SetDoNotAllowCopperPour(False)
        poly = z.Outline()
        poly.NewOutline()
        for x, y in pts:
            poly.Append(mm(x), mm(y))
        board.Add(z)

    def make_via_keepout(pts: List[Tuple[float, float]]) -> None:
        z = pcbnew.ZONE(board)
        z.SetIsRuleArea(True)
        ls = pcbnew.LSET()
        for lyr in (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu):
            ls.AddLayer(lyr)
        z.SetLayerSet(ls)
        z.SetDoNotAllowTracks(False)
        z.SetDoNotAllowVias(True)
        z.SetDoNotAllowPads(False)
        z.SetDoNotAllowCopperPour(False)
        poly = z.Outline()
        poly.NewOutline()
        for x, y in pts:
            poly.Append(mm(x), mm(y))
        board.Add(z)

    # Reserve the 5-LED status silkscreen label strip (PWR CAN BLE FLT HB at y=43.65) from vias
    make_via_keepout([(93.2, 42.3), (117.8, 42.3), (117.8, 44.95), (93.2, 44.95)])
    # Reserve U25 silkscreen label slot inside MCU & LOGIC CORE (85.0, 68.7) from stray vias
    make_via_keepout([(83.2, 67.9), (86.8, 67.9), (86.8, 69.5), (83.2, 69.5)])

    # Solid unbroken GND plane on In1.Cu (clearance=0.20, min_thick=0.16, spoke=0.22 keeps J16.A1/A12/B1/B12 thermal + single unbroken island)
    make_zone("GND", pcbnew.In1_Cu, [(1.0, 1.0), (149.0, 1.0), (149.0, 99.0), (1.0, 99.0)], prio=0, clearance_mm=0.20, min_thick_mm=0.16, full_conn=False)
    # In2.Cu +12V top high-current plane & +3V3 digital core island (extended to x=14.0 for U26)
    make_zone("+12V", pcbnew.In2_Cu, [(2.0, 2.0), (148.0, 2.0), (148.0, 41.0), (2.0, 41.0)], prio=1, clearance_mm=0.28, min_thick_mm=0.35, full_conn=True)
    make_zone("+3V3", pcbnew.In2_Cu, [(14.0, 42.0), (140.5, 42.0), (140.5, 88.0), (14.0, 88.0)], prio=1, clearance_mm=0.22, min_thick_mm=0.25, full_conn=True)

    # Temporary B.Cu wire_keepout polygon protecting the full +12V bus bar from J1..D1..U6..U13
    # Clear of J1 lug (y<=19.90), F3.1 (x=94.8, y>=28.75), and locked OUT_1..8 trunks (y<=21.05).
    make_wire_keepout(pcbnew.B_Cu, [
        (7.0, 20.4), (29.0, 20.4), (29.0, 21.8), (141.5, 21.8),
        (141.5, 34.6), (109.5, 34.6), (109.5, 31.8),
        (96.5, 31.8), (96.5, 28.4), (93.1, 28.4), (93.1, 31.8),
        (23.2, 31.8), (23.2, 23.8), (7.0, 23.8),
    ])


def _dist_pt_seg(px: float, py: float, x1: float, y1: float, x2: float, y2: float) -> float:
    dx, dy = x2 - x1, y2 - y1
    l2 = dx * dx + dy * dy
    if l2 < 1e-12:
        return ((px - x1) ** 2 + (py - y1) ** 2) ** 0.5
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / l2))
    return ((px - (x1 + t * dx)) ** 2 + (py - (y1 + t * dy)) ** 2) ** 0.5


def _bridge_disconnected_3v3(board: pcbnew.BOARD, min_clearance_mm: float = 0.25) -> int:
    """Detect disconnected +3V3 copper components (after In2.Cu zone split) and bridge them on B.Cu."""
    import heapq
    from collections import defaultdict, deque

    filler = pcbnew.ZONE_FILLER(board)
    filler.Fill(board.Zones())

    nets = board.GetNetsByName()
    net_3v3 = nets["+3V3"]
    z_list = [z for z in board.Zones() if z.GetNetname() == "+3V3" and z.GetLayer() == pcbnew.In2_Cu]
    p_list = z_list[0].GetFilledPolysList(pcbnew.In2_Cu) if z_list else None

    adj = defaultdict(set)
    def key(x: float, y: float) -> Tuple[float, float]:
        return (round(x, 3), round(y, 3))

    vias: Dict[Tuple[float, float], Tuple[str, Tuple[float, float]]] = {}
    for t in board.GetTracks():
        if t.GetNetname() != "+3V3":
            continue
        if t.Type() == pcbnew.PCB_VIA_T:
            vx, vy = pcbnew.ToMM(t.GetPosition().x), pcbnew.ToMM(t.GetPosition().y)
            k = ("PT", key(vx, vy))
            vias[key(vx, vy)] = k
            if p_list:
                for idx in range(p_list.OutlineCount()):
                    if p_list.Outline(idx).PointInside(t.GetPosition()):
                        adj[k].add(("ISLAND", idx))
                        adj[("ISLAND", idx)].add(k)

    for t in board.GetTracks():
        if t.GetNetname() != "+3V3" or t.Type() != pcbnew.PCB_TRACE_T:
            continue
        ks = ("PT", key(pcbnew.ToMM(t.GetStart().x), pcbnew.ToMM(t.GetStart().y)))
        ke = ("PT", key(pcbnew.ToMM(t.GetEnd().x), pcbnew.ToMM(t.GetEnd().y)))
        adj[ks].add(ke)
        adj[ke].add(ks)
        if p_list and t.GetLayer() == pcbnew.In2_Cu:
            for kpt, pt in ((ks, t.GetStart()), (ke, t.GetEnd())):
                for idx in range(p_list.OutlineCount()):
                    if p_list.Outline(idx).PointInside(pt):
                        adj[kpt].add(("ISLAND", idx))
                        adj[("ISLAND", idx)].add(kpt)

    for fp in board.GetFootprints():
        for pad in fp.Pads():
            if pad.GetNetname() != "+3V3":
                continue
            px, py = pcbnew.ToMM(pad.GetPosition().x), pcbnew.ToMM(pad.GetPosition().y)
            pk = ("PT", key(px, py))
            for vk, vnode in list(vias.items()):
                if abs(vk[0] - px) < 0.05 and abs(vk[1] - py) < 0.05:
                    adj[pk].add(vnode)
                    adj[vnode].add(pk)

    seen = set()
    comps = []
    for node in list(adj.keys()):
        if node in seen:
            continue
        comp = []
        q = deque([node])
        seen.add(node)
        while q:
            u = q.popleft()
            comp.append(u)
            for v in adj[u]:
                if v not in seen:
                    seen.add(v)
                    q.append(v)
        comps.append(comp)
    comps.sort(key=len, reverse=True)
    if len(comps) <= 1:
        return 0

    # Build B.Cu obstacle primitives (non-+3V3 tracks, vias, B.Cu/through pads, antenna keepout)
    step = 0.25
    gw, gh = int(round(150.0 / step)), int(round(100.0 / step))
    track_w = 0.30
    half_tw = track_w / 2.0
    blocked = bytearray(gw * gh)

    def block_box(x0: float, y0: float, x1: float, y1: float) -> None:
        ix0 = max(0, int((x0 - half_tw - min_clearance_mm) / step))
        ix1 = min(gw - 1, int((x1 + half_tw + min_clearance_mm) / step) + 1)
        iy0 = max(0, int((y0 - half_tw - min_clearance_mm) / step))
        iy1 = min(gh - 1, int((y1 + half_tw + min_clearance_mm) / step) + 1)
        for iy in range(iy0, iy1 + 1):
            base = iy * gw
            for ix in range(ix0, ix1 + 1):
                blocked[base + ix] = 1

    # Board edges & RF keepout
    for iy in range(gh):
        for ix in range(gw):
            x, y = ix * step, iy * step
            if x < 1.5 or x > 148.5 or y < 1.5 or y > 98.5 or (x >= 139.5 and 44.0 <= y <= 72.0):
                blocked[iy * gw + ix] = 1

    for fp in board.GetFootprints():
        for p in fp.Pads():
            if p.GetNetname() == "+3V3":
                continue
            if p.IsOnLayer(pcbnew.B_Cu) or p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH):
                bb = p.GetBoundingBox()
                block_box(pcbnew.ToMM(bb.GetLeft()), pcbnew.ToMM(bb.GetTop()), pcbnew.ToMM(bb.GetRight()), pcbnew.ToMM(bb.GetBottom()))

    for t in board.GetTracks():
        if t.GetNetname() == "+3V3":
            continue
        if t.Type() == pcbnew.PCB_VIA_T:
            vx, vy = pcbnew.ToMM(t.GetPosition().x), pcbnew.ToMM(t.GetPosition().y)
            r = pcbnew.ToMM(t.GetWidth(pcbnew.B_Cu)) / 2.0
            block_box(vx - r, vy - r, vx + r, vy + r)
        elif t.Type() == pcbnew.PCB_TRACE_T and t.GetLayer() == pcbnew.B_Cu:
            x1, y1 = pcbnew.ToMM(t.GetStart().x), pcbnew.ToMM(t.GetStart().y)
            x2, y2 = pcbnew.ToMM(t.GetEnd().x), pcbnew.ToMM(t.GetEnd().y)
            rw = pcbnew.ToMM(t.GetWidth()) / 2.0 + half_tw + min_clearance_mm
            ix0 = max(0, int((min(x1, x2) - rw) / step))
            ix1 = min(gw - 1, int((max(x1, x2) + rw) / step) + 1)
            iy0 = max(0, int((min(y1, y2) - rw) / step))
            iy1 = min(gh - 1, int((max(y1, y2) + rw) / step) + 1)
            for iy in range(iy0, iy1 + 1):
                py = iy * step
                base = iy * gw
                for ix in range(ix0, ix1 + 1):
                    if _dist_pt_seg(ix * step, py, x1, y1, x2, y2) <= rw:
                        blocked[base + ix] = 1

    # Also block B.Cu +12V bus bar region (J1/D1 lug + U6..U13 horizontal band)
    block_box(6.5, 6.5, 34.0, 24.5)
    block_box(23.0, 20.0, 145.0, 35.0)

    def astar_bcu(sx: float, sy: float, gx: float, gy: float) -> List[Tuple[float, float]] | None:
        s_ix, s_iy = int(round(sx / step)), int(round(sy / step))
        g_ix, g_iy = int(round(gx / step)), int(round(gy / step))
        # Temporarily allow grid nodes right on start/goal via pads
        open_q = [(abs(g_ix - s_ix) + abs(g_iy - s_iy), 0.0, s_ix, s_iy)]
        g_cost = {(s_ix, s_iy): 0.0}
        parent = {}
        dirs = [(1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
                (1, 1, 1.414), (1, -1, 1.414), (-1, 1, 1.414), (-1, -1, 1.414)]
        steps_left = 40000
        while open_q and steps_left > 0:
            steps_left -= 1
            _, cur_g, cx, cy = heapq.heappop(open_q)
            if (cx, cy) == (g_ix, g_iy):
                raw = [(gx, gy)]
                cur = (cx, cy)
                while cur in parent:
                    cur = parent[cur]
                    raw.append((cur[0] * step, cur[1] * step) if cur != (s_ix, s_iy) else (sx, sy))
                raw.reverse()
                # Merge collinear points
                merged = [raw[0]]
                for pt in raw[1:-1]:
                    p0, p1, p2 = merged[-1], pt, raw[raw.index(pt) + 1] if False else pt
                    merged.append(pt)
                merged.append(raw[-1])
                # Simple collinear compression
                clean = [merged[0]]
                for k in range(1, len(merged) - 1):
                    dx1 = round(merged[k][0] - clean[-1][0], 3)
                    dy1 = round(merged[k][1] - clean[-1][1], 3)
                    dx2 = round(merged[k + 1][0] - merged[k][0], 3)
                    dy2 = round(merged[k + 1][1] - merged[k][1], 3)
                    if abs(dx1 * dy2 - dy1 * dx2) > 1e-4:
                        clean.append(merged[k])
                clean.append(merged[-1])
                return clean
            if cur_g > g_cost.get((cx, cy), 1e18):
                continue
            for dx, dy, w in dirs:
                nx, ny = cx + dx, cy + dy
                if not (0 <= nx < gw and 0 <= ny < gh):
                    continue
                if blocked[ny * gw + nx] and not ((abs(nx - s_ix) <= 1 and abs(ny - s_iy) <= 1) or (abs(nx - g_ix) <= 1 and abs(ny - g_iy) <= 1)):
                    continue
                ng = cur_g + w
                if ng < g_cost.get((nx, ny), 1e18):
                    g_cost[(nx, ny)] = ng
                    parent[(nx, ny)] = (cx, cy)
                    h = ((g_ix - nx) ** 2 + (g_iy - ny) ** 2) ** 0.5
                    heapq.heappush(open_q, (ng + h, ng, nx, ny))
        return None

    main_vias = [x[1] for x in comps[0] if x[0] == "PT" and x[1] in vias]
    bridged = 0
    for c in comps[1:]:
        cvias = [x[1] for x in c if x[0] == "PT" and x[1] in vias]
        if not cvias:
            continue
        pairs = sorted(
            [((sv[0] - tv[0]) ** 2 + (sv[1] - tv[1]) ** 2, sv, tv) for sv in cvias for tv in main_vias],
            key=lambda z: z[0],
        )
        ok_path = None
        for _, sv, tv in pairs[:12]:
            ok_path = astar_bcu(sv[0], sv[1], tv[0], tv[1])
            if ok_path:
                break
        if not ok_path:
            print(f"WARNING: Could not auto-bridge +3V3 component vias={cvias[:3]}")
            continue
        for i in range(len(ok_path) - 1):
            x1, y1 = ok_path[i]
            x2, y2 = ok_path[i + 1]
            if abs(x1 - x2) > 1e-4 or abs(y1 - y2) > 1e-4:
                add_track(board, net_3v3, pcbnew.B_Cu, x1, y1, x2, y2, track_w, locked=True)
        main_vias.extend(cvias)
        bridged += 1
    return bridged


def post_ses_cleanup(board: pcbnew.BOARD) -> None:
    """Remove temporary FreeRouting rule areas, apply thermal vs solid pad connections, enforce rules, and assert 0 via-in-pad."""
    for z in list(board.Zones()):
        if z.GetIsRuleArea():
            board.Delete(z)

    by_ref = {f.GetReference(): f for f in board.GetFootprints()}

    # Signal/low-power through-hole connectors keep thermal reliefs so they solder easily (incl. all J16 USB-C pins)
    for ref in ("J11", "J12", "J13", "J14", "J15", "J16"):
        fp = by_ref.get(ref)
        if not fp:
            continue
        for pad in fp.Pads():
            pad.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_THERMAL)
            if ref == "J16" and pad.GetNumber() in ("A1", "A12", "B1", "B12"):
                pad.SetThermalGap(mm(0.14))
                pad.SetThermalSpokeAngleDegrees(45)
            elif ref == "J16" and pad.GetNumber() == "S1":
                pad.SetThermalGap(mm(0.14))
                pad.SetThermalSpokeAngleDegrees(0)

    # High-current terminals and SMD thermal/PowerPAD ground/power pads keep full solid connection
    full_refs_all = ("J1", "J2", "J3", "J4", "J5", "J6", "J7", "J8", "J9", "J10")
    for ref in full_refs_all:
        fp = by_ref.get(ref)
        if fp:
            for pad in fp.Pads():
                pad.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)

    for ref, pnum in (
        ("U1", "41"), ("U2", "9"), ("U3", "9"), ("U4", "7"),
        ("U6", "15"), ("U7", "15"), ("U8", "15"), ("U9", "15"),
        ("U10", "15"), ("U11", "15"), ("U12", "4"), ("U13", "4"),
        ("R116", "2"), ("C5", "2"), ("D39", "1"), ("C31", "2"),
        ("C54", "2"), ("D52", "2"), ("D49", "2"),
    ):
        fp = by_ref.get(ref)
        if fp:
            for pad in fp.Pads():
                if pad.GetNumber() == pnum:
                    pad.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)

    # Verify zero unlocked FreeRouting vias have their drill inside SMD pads (exact circle-vs-rect)
    smd_pad_boxes = []
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        for pad in fp.Pads():
            if pad.GetAttribute() == pcbnew.PAD_ATTRIB_SMD and pad.GetNumber():
                bb = pad.GetBoundingBox()
                smd_pad_boxes.append((
                    ref,
                    pad.GetNumber(),
                    pcbnew.ToMM(bb.GetLeft()),
                    pcbnew.ToMM(bb.GetTop()),
                    pcbnew.ToMM(bb.GetRight()),
                    pcbnew.ToMM(bb.GetBottom()),
                ))
    via_in_smd = []
    for tr in board.GetTracks():
        if isinstance(tr, pcbnew.PCB_VIA) and not tr.IsLocked():
            vx = pcbnew.ToMM(tr.GetPosition().x)
            vy = pcbnew.ToMM(tr.GetPosition().y)
            vr = pcbnew.ToMM(tr.GetDrillValue()) / 2.0
            for ref, pnum, x0, y0, x1, y1 in smd_pad_boxes:
                cx = max(x0, min(vx, x1))
                cy = max(y0, min(vy, y1))
                if ((vx - cx) ** 2 + (vy - cy) ** 2) ** 0.5 < vr:
                    via_in_smd.append((ref, pnum, round(vx, 3), round(vy, 3), tr.GetNetname()))
    if via_in_smd:
        raise RuntimeError(
            f"Found {len(via_in_smd)} unlocked FreeRouting via(s) inside SMD pads: {via_in_smd[:10]}"
        )

    # Note: Keep unlocked CH1..CH8 segments that escape a via farm (e.g. to sense/LED resistors like R74.1) intact;
    # genuine dead-end spurs are cleaned safely by the _pt_connected() iterative trimmer below.

    for tr in list(board.GetTracks()):
        if tr.Type() == pcbnew.PCB_TRACE_T and not tr.IsLocked() and tr.GetNetname() == "Net-(D31-A)":
            board.Delete(tr)

    widened = 0
    vias_fixed = 0
    min_w = mm(0.127)
    for tr in list(board.GetTracks()):
        if isinstance(tr, pcbnew.PCB_VIA):
            dr = pcbnew.ToMM(tr.GetDrillValue())
            w = pcbnew.ToMM(tr.GetWidth(pcbnew.F_Cu))
            if (w - dr) / 2.0 < 0.14:
                if dr > 0.25 and w >= 0.55:
                    tr.SetDrill(mm(0.25))
                else:
                    new_w = mm(round(dr + 0.30, 2))
                    for lyr in (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu):
                        tr.SetWidth(lyr, new_w)
                vias_fixed += 1
        elif tr.Type() == pcbnew.PCB_TRACE_T:
            if tr.GetWidth() < min_w:
                tr.SetWidth(min_w)
                widened += 1

    # Iteratively trim dangling In2.Cu +3V3 stubs and genuine dead-end unlocked stubs across all layers
    pad_boxes_by_net_layer: Dict[Tuple[str, int], List[Tuple[float, float, float, float]]] = {}
    for fp in board.GetFootprints():
        for p in fp.Pads():
            nname = p.GetNetname()
            if not nname:
                continue
            bb = p.GetBoundingBox()
            box = (
                pcbnew.ToMM(bb.GetLeft()) - 0.05,
                pcbnew.ToMM(bb.GetTop()) - 0.05,
                pcbnew.ToMM(bb.GetRight()) + 0.05,
                pcbnew.ToMM(bb.GetBottom()) + 0.05,
            )
            for lyr in (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu):
                if p.IsOnLayer(lyr) or p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH):
                    pad_boxes_by_net_layer.setdefault((nname, lyr), []).append(box)

    via_pts_all = [
        (t.GetNetname(), pcbnew.ToMM(t.GetPosition().x), pcbnew.ToMM(t.GetPosition().y), 0.05)
        for t in board.GetTracks()
        if isinstance(t, pcbnew.PCB_VIA)
    ]
    via_by_net: Dict[str, List[Tuple[float, float, float]]] = {}
    for vn, vx, vy, vr in via_pts_all:
        via_by_net.setdefault(vn, []).append((vx, vy, vr))

    via_pts = {(t.GetPosition().x, t.GetPosition().y) for t in board.GetTracks() if isinstance(t, pcbnew.PCB_VIA)}

    def _pt_connected(nname: str, lyr: int, px: int, py: int, self_tr: pcbnew.PCB_TRACK, traces_same: List[pcbnew.PCB_TRACK]) -> bool:
        pxm, pym = pcbnew.ToMM(px), pcbnew.ToMM(py)
        for x0, y0, x1, y1 in pad_boxes_by_net_layer.get((nname, lyr), ()):
            if x0 <= pxm <= x1 and y0 <= pym <= y1:
                return True
        for vx, vy, vr in via_by_net.get(nname, ()):
            if (pxm - vx) ** 2 + (pym - vy) ** 2 <= vr * vr:
                return True
        for otr in traces_same:
            if otr is self_tr:
                continue
            ox1, oy1 = pcbnew.ToMM(otr.GetStart().x), pcbnew.ToMM(otr.GetStart().y)
            ox2, oy2 = pcbnew.ToMM(otr.GetEnd().x), pcbnew.ToMM(otr.GetEnd().y)
            ow = pcbnew.ToMM(otr.GetWidth()) / 2.0 + 0.03
            if _dist_pt_seg(pxm, pym, ox1, oy1, ox2, oy2) <= ow:
                return True
        return False

    trimmed = 0
    while True:
        end_counts: Dict[Tuple[str, int, int, int], int] = {}
        traces = [tr for tr in board.GetTracks() if tr.Type() == pcbnew.PCB_TRACE_T]
        by_nl: Dict[Tuple[str, int], List[pcbnew.PCB_TRACK]] = {}
        for tr in traces:
            nname = tr.GetNetname()
            lyr = tr.GetLayer()
            by_nl.setdefault((nname, lyr), []).append(tr)
            for p in (tr.GetStart(), tr.GetEnd()):
                k = (nname, lyr, p.x, p.y)
                end_counts[k] = end_counts.get(k, 0) + 1
        deleted_any = False
        for tr in traces:
            nname = tr.GetNetname()
            lyr = tr.GetLayer()
            s, e = tr.GetStart(), tr.GetEnd()
            if nname == "+3V3" and lyr == pcbnew.In2_Cu:
                s_free = end_counts.get((nname, lyr, s.x, s.y), 0) == 1 and (s.x, s.y) not in via_pts
                e_free = end_counts.get((nname, lyr, e.x, e.y), 0) == 1 and (e.x, e.y) not in via_pts
                if s_free or e_free:
                    board.Delete(tr)
                    trimmed += 1
                    deleted_any = True
                    continue
            if not tr.IsLocked():
                if tr.GetLength() < mm(0.002) and (
                    end_counts.get((nname, lyr, s.x, s.y), 0) == 1
                    or end_counts.get((nname, lyr, e.x, e.y), 0) == 1
                ):
                    board.Delete(tr)
                    trimmed += 1
                    deleted_any = True
                    continue
                nl_traces = by_nl.get((nname, lyr), [])
                s_dead = end_counts.get((nname, lyr, s.x, s.y), 0) == 1 and not _pt_connected(nname, lyr, s.x, s.y, tr, nl_traces)
                e_dead = end_counts.get((nname, lyr, e.x, e.y), 0) == 1 and not _pt_connected(nname, lyr, e.x, e.y, tr, nl_traces)
                if s_dead or e_dead:
                    board.Delete(tr)
                    trimmed += 1
                    deleted_any = True
        if not deleted_any:
            break

    print(f"Post-SES cleanup: 0 via-in-pads, thermal/full split, widened {widened} traces, fixed {vias_fixed} vias, trimmed {trimmed} stubs.")


def add_high_current_bmask_openings(board: pcbnew.BOARD) -> None:
    """Expose B.Mask windows over B.Cu +12V bus bar and high-current trunks for optional solder/wire tinning."""
    for d in list(board.GetDrawings()):
        if isinstance(d, pcbnew.PCB_SHAPE) and d.GetLayer() == pcbnew.B_Mask:
            board.Delete(d)

    def fp_xy(ref: str) -> Tuple[float, float]:
        pos = board.FindFootprintByReference(ref).GetPosition()
        return pcbnew.ToMM(pos.x), pcbnew.ToMM(pos.y)

    # Subtract via keepouts from all B.Mask segments so no B.Mask tinning opening ever bridges a via
    via_keepout_ps = pcbnew.SHAPE_POLY_SET()
    for tr in board.GetTracks():
        if isinstance(tr, pcbnew.PCB_VIA):
            vx = pcbnew.ToMM(tr.GetPosition().x)
            vy = pcbnew.ToMM(tr.GetPosition().y)
            vr = pcbnew.ToMM(tr.GetWidth(pcbnew.B_Cu)) / 2.0 + 0.35
            idx = via_keepout_ps.NewOutline()
            for kx, ky in ((vx - vr, vy - vr), (vx + vr, vy - vr), (vx + vr, vy + vr), (vx - vr, vy + vr)):
                via_keepout_ps.Append(mm(kx), mm(ky), idx)

    seg_ps = pcbnew.SHAPE_POLY_SET()

    def add_bmask_seg(x0: float, y0: float, x1: float, y1: float, width_mm: float) -> None:
        dx, dy = x1 - x0, y1 - y0
        ln = (dx * dx + dy * dy) ** 0.5
        if ln < 1e-6:
            return
        hw = width_mm / 2.0
        ux, uy = dx / ln, dy / ln
        nx, ny = -uy, ux
        idx = seg_ps.NewOutline()
        pts_cap = [
            (x0 + nx * hw, y0 + ny * hw),
            (x1 + nx * hw, y1 + ny * hw),
            (x1 + ux * hw * 0.6 + nx * hw * 0.6, y1 + uy * hw * 0.6 + ny * hw * 0.6),
            (x1 + ux * hw, y1 + uy * hw),
            (x1 + ux * hw * 0.6 - nx * hw * 0.6, y1 + uy * hw * 0.6 - ny * hw * 0.6),
            (x1 - nx * hw, y1 - ny * hw),
            (x0 - nx * hw, y0 - ny * hw),
            (x0 - ux * hw * 0.6 - nx * hw * 0.6, y0 - uy * hw * 0.6 - ny * hw * 0.6),
            (x0 - ux * hw, y0 - uy * hw),
            (x0 - ux * hw * 0.6 + nx * hw * 0.6, y0 - uy * hw * 0.6 + ny * hw * 0.6),
        ]
        for px, py in pts_cap:
            seg_ps.Append(mm(px), mm(py), idx)

    # 1. B.Cu +12V bus bar opening (deflated 0.55mm inside filled zone, minus thermal via array keepouts so B.Mask stays tented)
    keepout_ps = pcbnew.SHAPE_POLY_SET()

    def add_keepout_rect(x0: float, y0: float, x1: float, y1: float) -> None:
        idx = keepout_ps.NewOutline()
        for kx, ky in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
            keepout_ps.Append(mm(kx), mm(ky), idx)

    d1x, d1y = fp_xy("D1")
    add_keepout_rect(d1x - 1.55, d1y + 5.60 - 1.25, d1x + 1.55, d1y + 5.60 + 1.25)
    add_keepout_rect(d1x - 1.55, d1y - 5.60 - 1.25, d1x + 1.55, d1y - 5.60 + 1.25)
    for ch in range(1, 7):
        ux, uy = fp_xy(f"U{5 + ch}")
        add_keepout_rect(ux - 1.65, uy - 2.30, ux + 1.65, uy + 2.30)
    for uref in ("U12", "U13"):
        ux, uy = fp_xy(uref)
        add_keepout_rect(ux - 4.35, uy + 1.5 - 4.75, ux + 4.35, uy + 1.5 + 4.75)

    bus_islands = 0
    for z in board.Zones():
        if z.GetLayer() == pcbnew.B_Cu and z.GetNetname() == "+12V":
            ps = pcbnew.SHAPE_POLY_SET(z.GetFilledPolysList(pcbnew.B_Cu))
            ps.Deflate(mm(0.55), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, mm(0.05))
            ps.BooleanSubtract(keepout_ps)
            ps.Fracture()
            for i in range(ps.OutlineCount()):
                outline = ps.Outline(i)
                if outline.Area() / 1e12 < 8.0:
                    continue
                sub_ps = pcbnew.SHAPE_POLY_SET()
                idx = sub_ps.NewOutline()
                for p_idx in range(outline.PointCount()):
                    pt_i = outline.CPoint(p_idx)
                    sub_ps.Append(pt_i.x, pt_i.y, idx)
                s = pcbnew.PCB_SHAPE(board)
                s.SetShape(pcbnew.SHAPE_T_POLY)
                s.SetLayer(pcbnew.B_Mask)
                s.SetFilled(True)
                s.SetWidth(0)
                s.SetPolyShape(sub_ps)
                board.Add(s)
                bus_islands += 1

    # 2. CH1..CH6 (3.0mm B.Cu -> 2.0mm B.Mask trunks)
    for ch in range(1, 7):
        ux, _ = fp_xy(f"U{5 + ch}")
        jx, _ = fp_xy(f"J{2 + ch}")
        bus_x = ux + 4.75
        add_bmask_seg(bus_x, 18.8, bus_x, 15.4, 2.0)
        add_bmask_seg(bus_x, 15.4, jx, 12.2, 2.0)
        add_bmask_seg(jx, 12.2, jx, 10.0, 2.0)

    # 3. CH7..CH8 (4.5mm B.Cu -> 3.5mm B.Mask trunks)
    for uref, jref in (("U12", "J9"), ("U13", "J10")):
        ux, _ = fp_xy(uref)
        jx, _ = fp_xy(jref)
        add_bmask_seg(ux - 2.54, 18.2, jx, 14.2, 3.5)
        add_bmask_seg(jx, 14.2, jx, 10.4, 3.5)

    # 4. F3.1 (+12V) 2.5mm B.Cu vertical aisle at x=94.8
    add_bmask_seg(94.8, 86.2, 94.8, 31.2, 1.6)

    # 5. V_12V_RGBW 2.5mm B.Cu trunk from F3.2 -> J15.1
    f3_fp = board.FindFootprintByReference("F3")
    j15_fp = board.FindFootprintByReference("J15")
    f3_out_pts = sorted(
        [(pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y))
         for p in f3_fp.Pads() if p.GetNumber() == "2"],
        key=lambda pt: (pt[1], pt[0]),
    )
    j15_p1 = next(p for p in j15_fp.Pads() if p.GetNumber() == "1")
    j15_x, j15_y = pcbnew.ToMM(j15_p1.GetPosition().x), pcbnew.ToMM(j15_p1.GetPosition().y)
    fx, _ = f3_out_pts[0]
    if j15_x - fx > 5.0:
        add_bmask_seg(fx + 2.45, j15_y, j15_x - 2.35, j15_y, 1.4)

    # 6. 1.2mm B.Mask tinning openings on 2.0mm B.Cu RGBW_R_N..RGBW_W_N drain trunks (clear of vias & J15 pads)
    j15_pad_x = {p.GetNumber(): pcbnew.ToMM(p.GetPosition().x) for p in j15_fp.Pads()}
    for qref, jpad in (("Q1", "2"), ("Q2", "3"), ("Q3", "4"), ("Q4", "5")):
        qx, qy = fp_xy(qref)
        dx = qx + 2.50
        vy0 = round(qy + 2.80, 2)
        jx_pin = j15_pad_x[jpad]
        diag_y = j15_y - abs(jx_pin - dx)
        if diag_y > vy0 + 0.05:
            dx_pin = abs(jx_pin - dx)
            y_lim = j15_y - (2.25 * 2.25 - dx_pin * dx_pin) ** 0.5 if dx_pin < 2.25 else diag_y
            v_end = min(diag_y, y_lim)
            if v_end > vy0 + 1.5:
                add_bmask_seg(dx, vy0 + 1.2, dx, v_end, 1.2)
            start_y = diag_y
            s_off = max(0.0, (vy0 + 1.2) - diag_y)
        else:
            start_y = vy0
            s_off = 1.2
        dx_v = jx_pin - dx
        dy_v = j15_y - start_y
        ln = (dx_v * dx_v + dy_v * dy_v) ** 0.5
        if ln > s_off + 2.5:
            add_bmask_seg(dx + s_off * dx_v / ln, start_y + s_off * dy_v / ln, jx_pin - 2.25 * dx_v / ln, j15_y - 2.25 * dy_v / ln, 1.2)

    seg_ps.BooleanSubtract(via_keepout_ps)
    seg_ps.Fracture()
    trunk_polys = 0
    for i in range(seg_ps.OutlineCount()):
        outline = seg_ps.Outline(i)
        if outline.Area() / 1e12 < 0.8:
            continue
        sub_ps = pcbnew.SHAPE_POLY_SET()
        idx = sub_ps.NewOutline()
        for p_idx in range(outline.PointCount()):
            pt_i = outline.CPoint(p_idx)
            sub_ps.Append(pt_i.x, pt_i.y, idx)
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_POLY)
        s.SetLayer(pcbnew.B_Mask)
        s.SetFilled(True)
        s.SetWidth(0)
        s.SetPolyShape(sub_ps)
        board.Add(s)
        trunk_polys += 1

    print(f"Added B.Mask solder-tinning openings ({bus_islands} +12V bus islands, {trunk_polys} trunk strips; all vias tented).")


def add_outer_copper_pours_and_fill(board: pcbnew.BOARD) -> None:
    """Add outer F.Cu GND, B.Cu GND, and high-current B.Cu +12V bus bar + B.Mask tinning openings, then fill all zones."""
    nets = board.GetNetsByName()

    def make_zone(net_name: str, layer: int, pts: List[Tuple[float, float]], prio: int, clearance_mm: float, min_thick_mm: float, full_conn: bool = False) -> None:
        z = pcbnew.ZONE(board)
        z.SetLayer(layer)
        z.SetNet(nets[net_name])
        z.SetAssignedPriority(prio)
        z.SetLocalClearance(mm(clearance_mm))
        z.SetMinThickness(mm(min_thick_mm))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL if full_conn else pcbnew.ZONE_CONNECTION_THERMAL)
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        z.SetThermalReliefGap(mm(0.22))
        z.SetThermalReliefSpokeWidth(mm(0.25))
        poly = z.Outline()
        poly.NewOutline()
        for x, y in pts:
            poly.Append(mm(x), mm(y))
        board.Add(z)

    full_board = [(1.0, 1.0), (149.0, 1.0), (149.0, 99.0), (1.0, 99.0)]
    make_zone("GND", pcbnew.F_Cu, full_board, prio=0, clearance_mm=0.25, min_thick_mm=0.18, full_conn=False)
    make_zone("GND", pcbnew.B_Cu, full_board, prio=0, clearance_mm=0.25, min_thick_mm=0.18, full_conn=False)

    # B.Cu +12V high-current bus bar linking J1 (15.2,13.5), D1.1 (26.5,25.4), and U6..U13 thermal vias
    # Wraps both above D1.2 and >=11mm around D1.1 into the U6..U13 bus band without any 1mm pinch.
    bus_bar_pts = [
        (6.5, 6.5),
        (33.8, 6.5),
        (33.8, 20.9),
        (106.5, 20.9),
        (106.5, 21.2),
        (141.5, 21.2),
        (141.5, 34.8),
        (109.5, 34.8),
        (109.5, 32.0),
        (23.2, 32.0),
        (23.2, 24.0),
        (6.5, 24.0),
    ]
    make_zone("+12V", pcbnew.B_Cu, bus_bar_pts, prio=2, clearance_mm=0.30, min_thick_mm=0.40, full_conn=True)

    # Solid F.Cu copper bridges over CH7 (U12) and CH8 (U13) pins 5-7 & 12-via farm (clear of LED57/58 at y=16.8)
    for ch, uref in ((7, "U12"), (8, "U13")):
        pos = board.FindFootprintByReference(uref).GetPosition()
        ux = pcbnew.ToMM(pos.x)
        out_pts = [(ux - 4.25, 18.1), (ux - 0.80, 18.1), (ux - 0.80, 20.9), (ux - 4.25, 20.9)]
        make_zone(f"/8-CH PROFET Outputs/OUT_{ch}", pcbnew.F_Cu, out_pts, prio=3, clearance_mm=0.25, min_thick_mm=0.25, full_conn=True)

    # Fill zones + bridge any In2.Cu +3V3 islands on B.Cu + re-fill once if bridged
    filler = pcbnew.ZONE_FILLER(board)
    ok = filler.Fill(board.Zones())
    if not ok:
        raise RuntimeError("pcbnew.ZONE_FILLER.Fill failed!")
    bridged = _bridge_disconnected_3v3(board)
    if bridged:
        filler.Fill(board.Zones())
        print(f"Auto-bridged {bridged} disconnected +3V3 component(s) cleanly on B.Cu.")
    add_high_current_bmask_openings(board)
    b_12v_poly = None
    in2_3v3_poly = None
    for z in board.Zones():
        if z.GetNetname() == "+12V" and z.GetLayer() == pcbnew.B_Cu:
            polys = z.GetFilledPolysList(pcbnew.B_Cu)
            cnt = polys.OutlineCount()
            if cnt != 1:
                raise RuntimeError(f"B.Cu +12V bus bar fragmented into {cnt} islands (expected 1)!")
            b_12v_poly = polys.Outline(0)
        elif z.GetNetname() == "+3V3" and z.GetLayer() == pcbnew.In2_Cu:
            polys = z.GetFilledPolysList(pcbnew.In2_Cu)
            cnt = polys.OutlineCount()
            if cnt != 1:
                raise RuntimeError(f"In2.Cu +3V3 plane fragmented into {cnt} islands (expected 1)!")
            in2_3v3_poly = polys.Outline(0)
        elif z.GetNetname() == "+12V" and z.GetLayer() == pcbnew.In2_Cu:
            cnt = z.GetFilledPolysList(pcbnew.In2_Cu).OutlineCount()
            if cnt != 1:
                raise RuntimeError(f"In2.Cu +12V plane fragmented into {cnt} islands (expected 1)!")
        elif z.GetNetname() == "GND" and z.GetLayer() == pcbnew.In1_Cu:
            cnt = z.GetFilledPolysList(pcbnew.In1_Cu).OutlineCount()
            if cnt != 1:
                raise RuntimeError(f"In1.Cu GND plane fragmented into {cnt} islands (expected 1)!")

    # Verify 0 signal traces remain on In1.Cu / In2.Cu
    inner_traces = [
        tr for tr in board.GetTracks()
        if tr.Type() == pcbnew.PCB_TRACE_T and tr.GetLayer() in (pcbnew.In1_Cu, pcbnew.In2_Cu)
    ]
    if inner_traces:
        raise RuntimeError(f"Found {len(inner_traces)} trace(s) on inner plane layers In1.Cu/In2.Cu!")

    # Verify all U6..U13 locked +12V thermal vias sit inside B.Cu +12V bus bar Outline(0)
    assert b_12v_poly is not None
    vias_12v = [
        tr for tr in board.GetTracks()
        if isinstance(tr, pcbnew.PCB_VIA) and tr.IsLocked() and tr.GetNetname() == "+12V"
    ]
    for uref, expected_count in [(f"U{5 + ch}", 5) for ch in range(1, 7)] + [("U12", 25), ("U13", 25)]:
        pos = board.FindFootprintByReference(uref).GetPosition()
        ux, uy = pcbnew.ToMM(pos.x), pcbnew.ToMM(pos.y)
        cy = uy + (1.5 if uref in ("U12", "U13") else 0.0)
        rx = 4.2 if uref in ("U12", "U13") else 1.5
        ry = 4.5 if uref in ("U12", "U13") else 2.0
        matched = [
            v for v in vias_12v
            if abs(pcbnew.ToMM(v.GetPosition().x) - ux) <= rx
            and abs(pcbnew.ToMM(v.GetPosition().y) - cy) <= ry
        ]
        if len(matched) != expected_count:
            raise RuntimeError(f"Expected {expected_count} locked +12V thermal vias on {uref}, found {len(matched)}")
        outside = [v for v in matched if not b_12v_poly.PointInside(v.GetPosition())]
        if outside:
            raise RuntimeError(f"{len(outside)} locked +12V thermal via(s) on {uref} are outside B.Cu +12V Outline(0)!")

    # Verify U26, C10, and U1.2 +3V3 vias sit inside In2.Cu +3V3 Outline(0)
    assert in2_3v3_poly is not None
    vias_3v3 = [
        tr for tr in board.GetTracks()
        if isinstance(tr, pcbnew.PCB_VIA) and tr.IsLocked() and tr.GetNetname() == "+3V3"
    ]
    u26_pads = {p.GetNumber(): (pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y)) for p in board.FindFootprintByReference("U26").Pads()}
    u26_cx = round((u26_pads["2"][0] + u26_pads["7"][0]) / 2.0, 2)
    c10_p = next(p for p in board.FindFootprintByReference("C10").Pads() if p.GetNetname() == "+3V3")
    c10x = pcbnew.ToMM(c10_p.GetPosition().x)
    u1_p2 = next(p for p in board.FindFootprintByReference("U1").Pads() if p.GetNumber() == "2")
    p2x, p2y = pcbnew.ToMM(u1_p2.GetPosition().x), pcbnew.ToMM(u1_p2.GetPosition().y)
    for label, tx, ty in (("U26", u26_cx, 61.8), ("C10", c10x, 52.8), ("U1.2", p2x, 48.20)):
        matches = [
            v for v in vias_3v3
            if abs(pcbnew.ToMM(v.GetPosition().x) - tx) < 0.05 and abs(pcbnew.ToMM(v.GetPosition().y) - ty) < 0.05
        ]
        if not matches:
            raise RuntimeError(f"Missing locked +3V3 via for {label} near ({tx}, {ty})")
        if not in2_3v3_poly.PointInside(matches[0].GetPosition()):
            raise RuntimeError(f"{label} +3V3 via at ({tx}, {ty}) is outside In2.Cu +3V3 Outline(0)!")

    print("Filled all 4-layer copper zones (verified 1 unbroken island each for B.Cu +12V, In2.Cu +12V/+3V3, In1.Cu GND; 0 inner signal traces; U6..U13 + U26/C10/U1.2 plane connections).")


def run_freerouting(dsn_path: Path, ses_path: Path, passes: int = 25, fast: bool = False) -> None:
    if not FREEROUTING_JAR.exists():
        raise FileNotFoundError(f"FreeRouting jar not found at {FREEROUTING_JAR}")
    if ses_path.exists():
        ses_path.unlink()
    env = os.environ.copy()
    cmd = [
        str(JAVA_BIN),
        "-Xms2g",
        "-Xmx4g",
        "-XX:+UseParallelGC",
        "-Djava.awt.headless=true",
        "-Duser.home=/tmp",
        "-jar",
        str(FREEROUTING_JAR),
        "--gui.enabled=false",
        "--usage_and_diagnostic_data.disable_analytics=true",
        "--router.autorouter.via_in_pad=false",
        "--router.autorouter.via_touching_pad=false",
        "--router.autorouter.fanout_via_pad_gap=0.15",
        "--router.fanout.min_escape_length_mm=0",
        "--router.fanout.max_passes=4",
        f"--router.autorouter.max_passes={15 if fast and passes == 25 else passes}",
        "-de",
        str(dsn_path),
        "-do",
        str(ses_path),
    ]
    if fast:
        cmd.extend([
            "--router.autorouter.fallback_strategies=none",
            "--router.autorouter.stagnation_pass_limit=4",
            "--router.trace_pull_tight_accuracy=100",
            "--router.optimizer.enabled=false",
        ])
    else:
        cmd.extend([
            "--router.autorouter.fallback_strategies=fanout-retry,direct-first",
            "--router.max_threads=12",
            "--router.optimizer.max_passes=1",
        ])
    print("Running FreeRouting:", " ".join(cmd))
    res = subprocess.run(cmd, env=env, text=True, capture_output=True, timeout=900)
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
    parser.add_argument("--fast", action="store_true", help="Use faster iteration FreeRouting profile (no fallback retries or optimizer)")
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
        dsn_txt = DSN_PATH.read_text(encoding="utf-8")
        if "(via_at_smd" not in dsn_txt:
            dsn_txt = re.sub(
                r'(\(structure\s*\n)',
                r'\1    (control (via_at_smd off))\n',
                dsn_txt,
                count=1,
            )
        dsn_txt = dsn_txt.replace("(layer In1.Cu\n      (type signal)", "(layer In1.Cu\n      (type power)")
        dsn_txt = dsn_txt.replace("(layer In2.Cu\n      (type signal)", "(layer In2.Cu\n      (type power)")
        assert "(layer In1.Cu\n      (type power)" in dsn_txt, "Failed to set In1.Cu to (type power) in DSN"
        assert "(layer In2.Cu\n      (type power)" in dsn_txt, "Failed to set In2.Cu to (type power) in DSN"
        DSN_PATH.write_text(dsn_txt, encoding="utf-8")
        print(f"Exported Specctra DSN (via_at_smd off, In1/In2 type power): {DSN_PATH}")
        run_freerouting(DSN_PATH, SES_PATH, passes=args.passes, fast=args.fast)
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
