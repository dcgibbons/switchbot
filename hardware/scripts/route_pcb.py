#!/usr/bin/env python3
"""Sync schematic netlist, pre-route Rev C power/low-side/differential copper, run FreeRouting, and fill 4-layer zones."""

from __future__ import annotations
import argparse
import os
import re
import subprocess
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

BOARD_W = 99.0
BOARD_H = 96.0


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
    pad_to_net: Dict[Tuple[str, str], str] = {}
    pin_check: Dict[str, Dict[str, str]] = {}
    for nname, nodes in nets.items():
        for ref, pin in nodes:
            pad_to_net[(ref, pin)] = nname
            pin_check.setdefault(ref, {})[pin] = nname

    for ref, pm in pin_check.items():
        if len(pm) == 2 and len(set(pm.values())) == 1:
            raise RuntimeError(f"Schematic short detected on 2-pin {ref}: {pm}")
    if pin_check.get("J12", {}).get("2") == "GND":
        raise RuntimeError("CAN_BUS_L (J12 pin 2) is shorted to GND in netlist!")

    for tr in list(board.GetTracks()):
        board.Delete(tr)

    net_objs: Dict[str, pcbnew.NETINFO_ITEM] = {
        str(name): ni for name, ni in board.GetNetsByName().items()
    }

    for nname in sorted(nets.keys()):
        if nname not in net_objs:
            ni = pcbnew.NETINFO_ITEM(board, nname)
            board.Add(ni)
            net_objs[nname] = ni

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
    """Place locked thermal/power vias, 12V->5V->3.3V trunks, short SW pours, 10x OUT drains, and +3V3 spine."""
    nets = board.GetNetsByName()
    net_gnd = nets["GND"]
    net_3v3 = nets["+3V3"]
    net_12v = nets["V_12V_LOGIC"]
    net_5v = nets["V_5V_SYS"]

    def pad_pos(ref: str, pad_num: str) -> Tuple[float, float, pcbnew.NETINFO_ITEM]:
        fp = board.FindFootprintByReference(ref)
        p = next(p for p in fp.Pads() if p.GetNumber() == pad_num)
        pos = p.GetPosition()
        return pcbnew.ToMM(pos.x), pcbnew.ToMM(pos.y), p.GetNet()

    def pads_by_net(ref: str, net_name: str) -> List[Tuple[float, float]]:
        fp = board.FindFootprintByReference(ref)
        return [
            (pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y))
            for p in fp.Pads()
            if p.GetNetname() == net_name
        ]

    # 1. 12V Power Entry: J1.1 -> D1.1 (SM8S28CA DO-218AB) -> F1.1/2 (1.5A PTC) -> D31.2/1 (B360A Schottky) -> C1..C5 -> U2.2 (VIN)
    j1_1x, j1_1y, net_j1 = pad_pos("J1", "1")
    d1_1x, d1_1y, _ = pad_pos("D1", "1")
    d1_2x, d1_2y, _ = pad_pos("D1", "2")
    f1_1x, f1_1y, _ = pad_pos("F1", "1")
    f1_2x, f1_2y, net_f1_d31 = pad_pos("F1", "2")
    d31_2x, d31_2y, _ = pad_pos("D31", "2")
    d31_1x, d31_1y, _ = pad_pos("D31", "1")
    c1_1x, c1_1y, _ = pad_pos("C1", "1")
    c2_1x, c2_1y, _ = pad_pos("C2", "1")
    c3_1x, c3_1y, _ = pad_pos("C3", "1")
    c4_1x, c4_1y, _ = pad_pos("C4", "1")
    c4_2x, c4_2y, _ = pad_pos("C4", "2")
    c5_1x, c5_1y, _ = pad_pos("C5", "1")
    c5_2x, c5_2y, _ = pad_pos("C5", "2")
    u2_1x, u2_1y, _ = pad_pos("U2", "1")
    u2_2x, u2_2y, _ = pad_pos("U2", "2")

    # J1.1 (14.0, 86.55) -> route right of J1.2 (14.0, 83.55) via x=16.4 into D1.1 (15.4, 79.55)
    add_track(board, net_j1, pcbnew.F_Cu, j1_1x, j1_1y, 16.4, j1_1y, 1.50)
    add_track(board, net_j1, pcbnew.F_Cu, 16.4, j1_1y, 16.4, 81.8, 1.50)
    add_track(board, net_j1, pcbnew.F_Cu, 16.4, 81.8, d1_1x, d1_1y, 1.50)
    # D1.1 (15.4, 79.55) -> route left of D1.2 (x=8.6) -> F1.1 (12.01, 60.4)
    add_track(board, net_j1, pcbnew.F_Cu, d1_1x, d1_1y, 8.6, d1_1y, 1.20)
    add_track(board, net_j1, pcbnew.F_Cu, 8.6, d1_1y, 8.6, f1_1y, 1.20)
    add_track(board, net_j1, pcbnew.F_Cu, 8.6, f1_1y, f1_1x, f1_1y, 1.20)
    # D1.2 (DO-218AB heatsink @ 15.4, 70.30) GND thermal/surge perimeter vias (non-via-in-pad) into In1.Cu/B.Cu GND
    for vx in (12.4, 13.9, 15.4, 16.9, 18.4):
        add_track(board, net_gnd, pcbnew.F_Cu, vx, d1_2y, vx, 64.55, 1.00)
        add_via(board, net_gnd, vx, 64.55, 0.70, 0.35, locked=True)
    for vx, vy in ((11.8, 76.25), (19.0, 76.25)):
        add_track(board, net_gnd, pcbnew.F_Cu, vx, d1_2y, vx, vy, 1.00)
        add_via(board, net_gnd, vx, vy, 0.70, 0.35, locked=True)

    # F1.2 (18.79, 60.4) -> D31.2 (13.4, 54.4)
    add_track(board, net_f1_d31, pcbnew.F_Cu, f1_2x, f1_2y, f1_2x, 56.9, 1.00)
    add_track(board, net_f1_d31, pcbnew.F_Cu, f1_2x, 56.9, d31_2x, 56.9, 1.00)
    add_track(board, net_f1_d31, pcbnew.F_Cu, d31_2x, 56.9, d31_2x, d31_2y, 1.00)

    # D31.1 (17.4, 54.4) -> spine x=20.75 (below D37 y<=50.9) -> C1.1, C2.1, C3.1 -> (24.6, 52.38) -> C4.1 -> C5.1 -> U2.2
    spine_x = 20.75
    add_track(board, net_12v, pcbnew.F_Cu, d31_1x, d31_1y, spine_x, d31_1y, 1.00)
    add_track(board, net_12v, pcbnew.F_Cu, spine_x, c3_1y, spine_x, c1_1y, 1.00)
    add_track(board, net_12v, pcbnew.F_Cu, spine_x, c1_1y, c1_1x, c1_1y, 1.00)
    add_track(board, net_12v, pcbnew.F_Cu, spine_x, c2_1y, c2_1x, c2_1y, 0.90)
    add_track(board, net_12v, pcbnew.F_Cu, spine_x, c3_1y, c3_1x, c3_1y, 0.85)
    add_track(board, net_12v, pcbnew.F_Cu, c3_1x, c3_1y, 24.45, c3_1y, 0.70)
    add_track(board, net_12v, pcbnew.F_Cu, 24.45, c3_1y, 24.45, c4_1y, 0.70)
    add_track(board, net_12v, pcbnew.F_Cu, 24.45, c4_1y, c4_1x, c4_1y, 0.70)
    add_track(board, net_12v, pcbnew.F_Cu, c4_1x, c4_1y, c5_1x, c5_1y, 0.70)
    add_track(board, net_12v, pcbnew.F_Cu, c5_1x, c5_1y, round(u2_2x - 1.5, 2), u2_2y, 0.65)
    add_track(board, net_12v, pcbnew.F_Cu, round(u2_2x - 1.5, 2), u2_2y, u2_2x, u2_2y, 0.65)
    # U2 VIN bypass return (C4.2 <-> C5.2 <-> U2.1) + GND via
    add_track(board, net_gnd, pcbnew.F_Cu, c4_2x, c4_2y, c5_2x, c5_2y, 0.60)
    add_track(board, net_gnd, pcbnew.F_Cu, c5_2x, c5_2y, u2_1x, u2_1y, 0.60)
    add_via(board, net_gnd, round((c4_2x + c5_2x) / 2, 2), round(c5_2y - 1.15, 2), 0.60, 0.30, locked=True)
    add_track(board, net_gnd, pcbnew.F_Cu, c5_2x, c5_2y, round((c4_2x + c5_2x) / 2, 2), round(c5_2y - 1.15, 2), 0.50)

    # 2. Tight SW Nodes (0 vias, < 4mm): U2.8 -> L1.1 and U3.3 -> L2.1
    u2_8x, u2_8y, net_u2_sw = pad_pos("U2", "8")
    l1_1x, l1_1y, _ = pad_pos("L1", "1")
    add_track(board, net_u2_sw, pcbnew.F_Cu, u2_8x, u2_8y, 38.00, u2_8y, 0.55)
    add_track(board, net_u2_sw, pcbnew.F_Cu, 38.00, u2_8y, l1_1x, l1_1y, 1.30)

    l1_2x, l1_2y, _ = pad_pos("L1", "2")
    c8_1x, c8_1y, _ = pad_pos("C8", "1")
    c9_1x, c9_1y, _ = pad_pos("C9", "1")
    c10_1x, c10_1y, _ = pad_pos("C10", "1")
    d36_2x, d36_2y, _ = pad_pos("D36", "2")
    d36_1x, d36_1y, net_5v_or = pad_pos("D36", "1")
    c12_1x, c12_1y, _ = pad_pos("C12", "1")
    u3_4x, u3_4y, _ = pad_pos("U3", "4")
    u3_3x, u3_3y, net_u3_lx = pad_pos("U3", "3")
    l2_1x, l2_1y, _ = pad_pos("L2", "1")
    l2_2x, l2_2y, _ = pad_pos("L2", "2")

    # V_5V_SYS routes cleanly along y=50.45 above C8..C10 and D36
    bus_5v_y = 50.45
    add_track(board, net_5v, pcbnew.F_Cu, l1_2x, l1_2y, l1_2x, bus_5v_y, 0.90)
    add_track(board, net_5v, pcbnew.F_Cu, c8_1x, bus_5v_y, d36_2x, bus_5v_y, 0.90)
    add_track(board, net_5v, pcbnew.F_Cu, d36_2x, bus_5v_y, d36_2x, d36_2y, 0.90)
    for cx, cy in ((c8_1x, c8_1y), (c9_1x, c9_1y), (c10_1x, c10_1y)):
        add_track(board, net_5v, pcbnew.F_Cu, cx, bus_5v_y, cx, cy, 0.85)
    add_via(board, net_5v, round(l1_2x - 1.2, 2), bus_5v_y, 0.65, 0.30, locked=True)

    # V_5V_OR: D36.1 -> clear BELOW C8..C10 (y=55.30) -> C12.1 -> U3.4
    or_y = 55.30
    add_track(board, net_5v_or, pcbnew.F_Cu, d36_1x, d36_1y, d36_1x, or_y, 0.85)
    add_track(board, net_5v_or, pcbnew.F_Cu, d36_1x, or_y, c12_1x, or_y, 0.85)
    add_track(board, net_5v_or, pcbnew.F_Cu, c12_1x, or_y, c12_1x, c12_1y, 0.85)
    add_track(board, net_5v_or, pcbnew.F_Cu, u3_4x, or_y, u3_4x, u3_4y, 0.60)
    add_track(board, net_u3_lx, pcbnew.F_Cu, u3_3x, u3_3y, 38.80, u3_3y, 0.70)
    add_track(board, net_u3_lx, pcbnew.F_Cu, 38.80, u3_3y, l2_1x, l2_1y, 0.85)

    # 3. +3V3 Spine: L2.2 -> C13/C15 -> In2.Cu +3V3 plane, and U1.2 <-> C31..C33 -> In2.Cu +3V3 plane
    c13x, c13y = pads_by_net("C13", "+3V3")[0]
    c15x, c15y = pads_by_net("C15", "+3V3")[0]
    add_track(board, net_3v3, pcbnew.F_Cu, l2_2x, l2_2y, c13x, l2_2y, 0.80)
    add_track(board, net_3v3, pcbnew.F_Cu, c13x, c13y, c15x, c15y, 0.70)
    c13_vy = round(c13y - 1.35, 2)
    add_track(board, net_3v3, pcbnew.F_Cu, c13x, c13y, c13x, c13_vy, 0.60)
    add_via(board, net_3v3, c13x, c13_vy, 0.60, 0.30, locked=True)

    p2x, p2y, _ = pad_pos("U1", "2")
    c_v33_pts = sorted(pads_by_net(cref, "+3V3")[0] for cref in ("C31", "C32", "C33"))
    bus_y = 37.85
    for cx, cy in c_v33_pts:
        add_track(board, net_3v3, pcbnew.F_Cu, cx, cy, cx, bus_y, 0.60)
    bus_x0 = min(p2x, c_v33_pts[0][0])
    bus_x1 = max(p2x, c_v33_pts[-1][0])
    add_track(board, net_3v3, pcbnew.F_Cu, bus_x0, bus_y, bus_x1, bus_y, 0.60)
    add_track(board, net_3v3, pcbnew.F_Cu, p2x, bus_y, p2x, p2y, 0.60)
    add_via(board, net_3v3, c_v33_pts[1][0], bus_y, 0.60, 0.30, locked=True)
    add_via(board, net_3v3, p2x, bus_y, 0.60, 0.30, locked=True)

    # 4. 10-CH SmartFET Outputs (NCV8402ASTT1G: 1=G, 2=D/Tab, 3=S): bridge lead 2 <-> Tab 2 & drop Source GND via
    for ch in range(1, 11):
        fp = board.FindFootprintByReference(f"Q{ch}")
        drain_pads = sorted(
            [(pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y), p.GetNet()) for p in fp.Pads() if p.GetNumber() == "2"],
            key=lambda pt: pt[1],
        )
        tab_x, tab_y, qnet = drain_pads[0]
        lead2_x, lead2_y, _ = drain_pads[-1]
        add_track(board, qnet, pcbnew.F_Cu, lead2_x, lead2_y, tab_x, tab_y, 0.80)

        sx, sy, _ = pad_pos(f"Q{ch}", "3")
        add_track(board, net_gnd, pcbnew.F_Cu, sx, sy, round(sx, 2), round(sy + 1.55, 2), 0.45)
        add_via(board, net_gnd, round(sx, 2), round(sy + 1.55, 2), 0.55, 0.25, locked=True)

    # 5. Short-Proof 5V RGB V_RGB_CLAMP trunk (0.80 mm), 4x US1M surge clamps, SMBJ6.0A D12, Q16 BCP53-16 & GND vias
    d70_1x, d70_1y, net_rgb_clamp = pad_pos("D70", "1")
    d70_2x, d70_2y, net_rgb1_node = pad_pos("D70", "2")
    d71_1x, d71_1y, _ = pad_pos("D71", "1")
    d71_2x, d71_2y, _ = pad_pos("D71", "2")
    d72_1x, d72_1y, _ = pad_pos("D72", "1")
    d72_2x, d72_2y, net_rgb2_node = pad_pos("D72", "2")
    d73_1x, d73_1y, _ = pad_pos("D73", "1")
    d73_2x, d73_2y, _ = pad_pos("D73", "2")
    d12_1x, d12_1y, _ = pad_pos("D12", "1")
    d12_2x, d12_2y, _ = pad_pos("D12", "2")
    q16_ex, q16_ey, _ = pad_pos("Q16", "3")
    q16_fp = board.FindFootprintByReference("Q16")
    q16_c_pads = sorted(
        [(pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y)) for p in q16_fp.Pads() if p.GetNumber() == "2"],
        key=lambda pt: pt[0],
    )
    q16_lead2_x, q16_lead2_y = q16_c_pads[0]
    q16_tab_x, q16_tab_y = q16_c_pads[-1]
    f2_1x, f2_1y, _ = pad_pos("F2", "1")
    f3_1x, f3_1y, _ = pad_pos("F3", "1")

    # V_RGB_CLAMP: F.Cu pad taps + via-linked 0.80mm B.Cu trunk across D70.1/D72.1/D12.1/Q16.3 (clear of R125..R128 & D73)
    for vx in (70.30, 78.20, 86.60):
        add_via(board, net_rgb_clamp, vx, 71.00, 0.65, 0.30, locked=True)
    add_track(board, net_rgb_clamp, pcbnew.B_Cu, 70.30, 71.00, 86.60, 71.00, 0.80)
    add_track(board, net_rgb_clamp, pcbnew.F_Cu, 70.30, 71.00, d70_1x, d70_1y, 0.80)
    add_track(board, net_rgb_clamp, pcbnew.F_Cu, 78.20, 71.00, d72_1x, d72_1y, 0.80)
    add_track(board, net_rgb_clamp, pcbnew.F_Cu, 86.60, 71.00, 86.60, d12_1y, 0.80)
    add_track(board, net_rgb_clamp, pcbnew.F_Cu, 86.60, d12_1y, d12_1x, d12_1y, 0.80)
    add_track(board, net_rgb_clamp, pcbnew.F_Cu, 86.60, 71.00, 86.60, q16_ey, 0.80)
    add_track(board, net_rgb_clamp, pcbnew.F_Cu, 86.60, q16_ey, q16_ex, q16_ey, 0.80)

    # Surge-rated 0.60mm F.Cu clamp links (F2.1 <-> D70.2 <-> D71.1, F3.1 <-> D72.2 <-> D73.1)
    add_track(board, net_rgb1_node, pcbnew.F_Cu, d70_2x, d70_2y, f2_1x, 75.4, 0.60)
    add_track(board, net_rgb1_node, pcbnew.F_Cu, f2_1x, 75.4, f2_1x, 71.4, 0.60)
    add_track(board, net_rgb1_node, pcbnew.F_Cu, f2_1x, 71.4, d71_1x, d71_1y, 0.60)
    add_track(board, net_rgb1_node, pcbnew.F_Cu, f2_1x, 75.4, f2_1x, f2_1y, 0.60)

    add_track(board, net_rgb2_node, pcbnew.F_Cu, d72_2x, d72_2y, f3_1x, 75.4, 0.60)
    add_track(board, net_rgb2_node, pcbnew.F_Cu, f3_1x, 75.4, f3_1x, 71.4, 0.60)
    add_track(board, net_rgb2_node, pcbnew.F_Cu, f3_1x, 71.4, d73_1x, d73_1y, 0.60)
    add_track(board, net_rgb2_node, pcbnew.F_Cu, f3_1x, 75.4, f3_1x, f3_1y, 0.60)

    # Bridge Q16 Collector lead 2 <-> Tab 2 & drop GND return vias directly beside D71.2, D73.2, D12.2, and Q16 Tab
    add_track(board, net_gnd, pcbnew.F_Cu, q16_lead2_x, q16_lead2_y, q16_tab_x, q16_tab_y, 0.80)
    for gx, gy, vx, vy in (
        (d71_2x, d71_2y, d71_2x, 77.20),
        (d73_2x, d73_2y, d73_2x, 77.20),
        (d12_2x, d12_2y, 91.30, d12_2y),
        (q16_tab_x, q16_tab_y, round(q16_tab_x, 2), round(q16_tab_y - 2.30, 2)),
        (q16_tab_x, q16_tab_y, round(q16_tab_x + 1.50, 2), round(q16_tab_y - 2.30, 2)),
        (q16_tab_x, q16_tab_y, round(q16_tab_x, 2), round(q16_tab_y + 2.30, 2)),
        (q16_tab_x, q16_tab_y, round(q16_tab_x + 1.50, 2), round(q16_tab_y + 2.30, 2)),
    ):
        add_track(board, net_gnd, pcbnew.F_Cu, gx, gy, vx, vy, 0.70)
        add_via(board, net_gnd, vx, vy, 0.65, 0.30, locked=True)

    print("Pre-routed and locked 12V->D1->F1->D31->5V->3.3V trunks, SW pours, NCV8402 drain bridges/GND vias, +3V3 spine, and V_RGB_CLAMP/US1M/SMBJ6.0A/BCP53-16 vias.")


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

    # Reserve top-right branding block, PWR/CAN/HB labels, 10-CH LED '1..10' left gaps, and behind-connector Pin 1 strips from vias
    make_via_keepout([(53.0, 1.2), (89.5, 1.2), (89.5, 6.8), (53.0, 6.8)])
    make_via_keepout([(6.5, 56.8), (9.9, 56.8), (9.9, 71.2), (6.5, 71.2)])
    for cx in [13.0, 20.8, 28.6, 36.4, 44.2, 52.2, 60.0, 67.8, 75.6, 83.4]:
        make_via_keepout([(cx - 3.6, 24.4), (cx - 1.6, 24.4), (cx - 1.6, 26.2), (cx - 3.6, 26.2)])
    # Beside Micro-Fit 3.0 header Pin 1 cues & RESET/BOOT button labels
    make_via_keepout([(16.5, 8.5), (18.1, 8.5), (18.1, 10.4), (16.5, 10.4)])
    make_via_keepout([(8.6, 85.6), (10.2, 85.6), (10.2, 87.5), (8.6, 87.5)])
    make_via_keepout([(47.7, 85.6), (49.3, 85.6), (49.3, 87.5), (47.7, 87.5)])
    make_via_keepout([(65.7, 85.6), (67.3, 85.6), (67.3, 87.5), (65.7, 87.5)])
    make_via_keepout([(86.7, 85.6), (88.3, 85.6), (88.3, 87.5), (86.7, 87.5)])
    make_via_keepout([(20.0, 13.5), (24.0, 13.5), (24.0, 15.0), (20.0, 15.0)])
    make_via_keepout([(12.5, 80.8), (15.5, 80.8), (15.5, 82.5), (12.5, 82.5)])
    make_via_keepout([(42.4, 80.8), (45.4, 80.8), (45.4, 82.5), (42.4, 82.5)])
    make_via_keepout([(60.4, 80.8), (63.4, 80.8), (63.4, 82.5), (60.4, 82.5)])
    make_via_keepout([(81.4, 80.8), (84.4, 80.8), (84.4, 82.5), (81.4, 82.5)])
    make_via_keepout([(66.5, 36.2), (72.0, 36.2), (72.0, 38.4), (66.5, 38.4)])
    make_via_keepout([(66.8, 55.1), (71.6, 55.1), (71.6, 56.9), (66.8, 56.9)])

    # Solid unbroken GND plane on In1.Cu (99x96mm)
    make_zone("GND", pcbnew.In1_Cu, [(1.0, 1.0), (98.0, 1.0), (98.0, 95.0), (1.0, 95.0)], prio=0, clearance_mm=0.20, min_thick_mm=0.16, full_conn=False)
    # In2.Cu +3V3 plane & local V_5V_SYS island (clear of U1 antenna bay x >= 92.5)
    make_zone("+3V3", pcbnew.In2_Cu, [(1.5, 1.5), (92.5, 1.5), (92.5, 94.5), (1.5, 94.5)], prio=1, clearance_mm=0.22, min_thick_mm=0.25, full_conn=True)
    make_zone("V_5V_SYS", pcbnew.In2_Cu, [(27.5, 49.0), (46.0, 49.0), (46.0, 61.0), (27.5, 61.0)], prio=2, clearance_mm=0.25, min_thick_mm=0.30, full_conn=True)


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

    step = 0.25
    gw, gh = int(round(BOARD_W / step)), int(round(BOARD_H / step))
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

    u1_pos = board.FindFootprintByReference("U1").GetPosition()
    u1x, u1y = pcbnew.ToMM(u1_pos.x), pcbnew.ToMM(u1_pos.y)
    for iy in range(gh):
        for ix in range(gw):
            x, y = ix * step, iy * step
            if x < 1.5 or x > BOARD_W - 1.5 or y < 1.5 or y > BOARD_H - 1.5 or (x >= u1x + 6.5 and (u1y - 24.5) <= y <= (u1y + 24.5)):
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

    def astar_bcu(sx: float, sy: float, gx: float, gy: float) -> List[Tuple[float, float]] | None:
        s_ix, s_iy = int(round(sx / step)), int(round(sy / step))
        g_ix, g_iy = int(round(gx / step)), int(round(gy / step))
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
                clean = [raw[0]]
                for k in range(1, len(raw) - 1):
                    dx1 = round(raw[k][0] - clean[-1][0], 3)
                    dy1 = round(raw[k][1] - clean[-1][1], 3)
                    dx2 = round(raw[k + 1][0] - raw[k][0], 3)
                    dy2 = round(raw[k + 1][1] - raw[k][1], 3)
                    if abs(dx1 * dy2 - dy1 * dx2) > 1e-4:
                        clean.append(raw[k])
                clean.append(raw[-1])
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

    # Low-power headers (J16 USB-C) keep thermal relief on shield; THT Micro-Fit headers use solid connection to prevent trapped F.Cu thermal islands
    for ref in ("J1", "J3", "J11", "J12", "J13"):
        fp = by_ref.get(ref)
        if fp:
            for pad in fp.Pads():
                if pad.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
                    continue
                pad.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)

    j16_fp = by_ref.get("J16")
    if j16_fp:
        for pad in j16_fp.Pads():
            if pad.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
                continue
            if pad.GetNumber() == "S1":
                pad.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_THERMAL)
                pad.SetThermalGap(mm(0.14))
                pad.SetThermalSpokeAngleDegrees(0)
            else:
                pad.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)

    for ref, pnum in (("U1", "41"), ("U2", "9")):
        fp = by_ref.get(ref)
        if fp:
            for pad in fp.Pads():
                if pad.GetNumber() == pnum:
                    pad.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)

    # Q1..Q10 pad 3 (Source GND) already routes directly on F.Cu to dedicated GND vias; skip outer F.Cu thermal spokes
    for ref, pnum in [(f"Q{ch}", "3") for ch in range(1, 11)]:
        fp = by_ref.get(ref)
        if fp:
            for pad in fp.Pads():
                if pad.GetNumber() == pnum:
                    pad.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_NONE)

    # Verify zero vias have their drill inside non-whitelisted SMD pads (exact circle-vs-rect)
    THERMAL_PAD_WHITELIST = {("U1", "41"), ("U2", "9")}
    smd_pad_boxes = []
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        for pad in fp.Pads():
            pnum = pad.GetNumber()
            if (ref, pnum) in THERMAL_PAD_WHITELIST:
                continue
            if pad.GetAttribute() == pcbnew.PAD_ATTRIB_SMD and pnum:
                bb = pad.GetBoundingBox()
                smd_pad_boxes.append((
                    ref,
                    pnum,
                    pcbnew.ToMM(bb.GetLeft()),
                    pcbnew.ToMM(bb.GetTop()),
                    pcbnew.ToMM(bb.GetRight()),
                    pcbnew.ToMM(bb.GetBottom()),
                ))
    via_in_smd = []
    for tr in board.GetTracks():
        if isinstance(tr, pcbnew.PCB_VIA):
            vx = pcbnew.ToMM(tr.GetPosition().x)
            vy = pcbnew.ToMM(tr.GetPosition().y)
            vr = pcbnew.ToMM(tr.GetDrillValue()) / 2.0 + 0.02
            for ref, pnum, x0, y0, x1, y1 in smd_pad_boxes:
                cx = max(x0, min(vx, x1))
                cy = max(y0, min(vy, y1))
                if ((vx - cx) ** 2 + (vy - cy) ** 2) ** 0.5 < vr:
                    via_in_smd.append((ref, pnum, round(vx, 3), round(vy, 3), tr.GetNetname()))
    if via_in_smd:
        raise RuntimeError(
            f"Found {len(via_in_smd)} via(s) inside SMD pads: {via_in_smd[:10]}"
        )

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
            nl_traces = by_nl.get((nname, lyr), [])
            if nname == "+3V3" and lyr == pcbnew.In2_Cu:
                s_free = end_counts.get((nname, lyr, s.x, s.y), 0) == 1 and (s.x, s.y) not in via_pts
                e_free = end_counts.get((nname, lyr, e.x, e.y), 0) == 1 and (e.x, e.y) not in via_pts
                if s_free or e_free:
                    if tr in nl_traces:
                        nl_traces.remove(tr)
                    board.Delete(tr)
                    trimmed += 1
                    deleted_any = True
                    continue
            if not tr.IsLocked():
                if tr.GetLength() < mm(0.002) and (
                    end_counts.get((nname, lyr, s.x, s.y), 0) == 1
                    or end_counts.get((nname, lyr, e.x, e.y), 0) == 1
                ):
                    if tr in nl_traces:
                        nl_traces.remove(tr)
                    board.Delete(tr)
                    trimmed += 1
                    deleted_any = True
                    continue
                s_dead = end_counts.get((nname, lyr, s.x, s.y), 0) == 1 and not _pt_connected(nname, lyr, s.x, s.y, tr, nl_traces)
                e_dead = end_counts.get((nname, lyr, e.x, e.y), 0) == 1 and not _pt_connected(nname, lyr, e.x, e.y, tr, nl_traces)
                if s_dead or e_dead:
                    if tr in nl_traces:
                        nl_traces.remove(tr)
                    board.Delete(tr)
                    trimmed += 1
                    deleted_any = True
        if not deleted_any:
            break

    # Split locked segments at any unlocked same-net T-junction endpoint so KiCad never reports track_dangling
    splits = 0
    for tr in list(board.GetTracks()):
        if tr.Type() != pcbnew.PCB_TRACE_T or not tr.IsLocked():
            continue
        sx, sy = pcbnew.ToMM(tr.GetStart().x), pcbnew.ToMM(tr.GetStart().y)
        ex, ey = pcbnew.ToMM(tr.GetEnd().x), pcbnew.ToMM(tr.GetEnd().y)
        nname, lyr = tr.GetNetname(), tr.GetLayer()
        dx, dy = ex - sx, ey - sy
        seg_l2 = dx * dx + dy * dy
        if seg_l2 < 1e-6:
            continue
        t_split = None
        split_pt = None
        for otr in board.GetTracks():
            if otr.Type() != pcbnew.PCB_TRACE_T or otr.IsLocked() or otr.GetNetname() != nname or otr.GetLayer() != lyr:
                continue
            for pt in (otr.GetStart(), otr.GetEnd()):
                px, py = pcbnew.ToMM(pt.x), pcbnew.ToMM(pt.y)
                t = ((px - sx) * dx + (py - sy) * dy) / seg_l2
                if 0.02 < t < 0.98:
                    dist = ((px - (sx + t * dx)) ** 2 + (py - (sy + t * dy)) ** 2) ** 0.5
                    if dist < 0.02:
                        t_split = t
                        split_pt = pt
                        break
            if split_pt is not None:
                break
        if split_pt is not None:
            net_obj, w, s_pt, e_pt = tr.GetNet(), tr.GetWidth(), tr.GetStart(), tr.GetEnd()
            board.Delete(tr)
            for a, z in ((s_pt, split_pt), (split_pt, e_pt)):
                nt = pcbnew.PCB_TRACK(board)
                nt.SetNet(net_obj)
                nt.SetLayer(lyr)
                nt.SetWidth(w)
                nt.SetStart(a)
                nt.SetEnd(z)
                nt.SetLocked(True)
                board.Add(nt)
            splits += 1

    print(f"Post-SES cleanup: 0 via-in-pads, thermal/full split, widened {widened} traces, fixed {vias_fixed} vias, trimmed {trimmed} stubs, split {splits} T-junction(s).")


def _stitch_isolated_bcu_gnd_islands(board: pcbnew.BOARD, filler: pcbnew.ZONE_FILLER) -> int:
    """Drop 1 GND stitching via into any B.Cu GND copper island that currently contains 0 GND vias."""
    nets = board.GetNetsByName()
    net_gnd = nets["GND"]
    bcu_zones = [z for z in board.Zones() if z.GetNetname() == "GND" and z.GetLayer() == pcbnew.B_Cu]
    if not bcu_zones:
        return 0

    gnd_pth_pts = [
        (pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y))
        for fp in board.GetFootprints()
        for p in fp.Pads()
        if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH and p.GetNetname() == "GND"
    ]
    keepout_rects = [
        (53.0, 1.2, 89.5, 6.8),
        (61.0, 7.6, 79.5, 9.4),
        (20.0, 13.5, 24.0, 15.0),
        (14.5, 80.8, 17.5, 82.5),
        (41.5, 80.8, 44.5, 82.5),
        (57.5, 80.8, 60.5, 82.5),
        (76.0, 80.8, 79.0, 82.5),
        (66.5, 36.2, 72.0, 38.4),
        (66.8, 55.1, 71.6, 56.9),
    ]

    polys = bcu_zones[0].GetFilledPolysList(pcbnew.B_Cu)
    all_vias = [t for t in board.GetTracks() if isinstance(t, pcbnew.PCB_VIA)]
    stitched = 0
    for idx in range(polys.OutlineCount()):
        isl = polys.Outline(idx)
        bb = isl.BBox()
        x0, y0 = pcbnew.ToMM(bb.GetLeft()), pcbnew.ToMM(bb.GetTop())
        x1, y1 = pcbnew.ToMM(bb.GetRight()), pcbnew.ToMM(bb.GetBottom())
        has_gnd_via = any(v.GetNetname() == "GND" and isl.PointInside(v.GetPosition()) for v in all_vias)
        if has_gnd_via:
            continue
        has_gnd_pth = any(isl.PointInside(pcbnew.VECTOR2I(mm(px), mm(py))) for px, py in gnd_pth_pts)
        if not has_gnd_pth and (x1 - x0) * (y1 - y0) < 4.0:
            continue

        chosen = None
        gx = x0 + 0.5
        while gx <= x1 - 0.5 and chosen is None:
            gy = y0 + 0.5
            while gy <= y1 - 0.5 and chosen is None:
                if gx >= 92.0 or not isl.PointInside(pcbnew.VECTOR2I(mm(gx), mm(gy))):
                    gy += 0.5
                    continue
                if any(kx0 <= gx <= kx1 and ky0 <= gy <= ky1 for kx0, ky0, kx1, ky1 in keepout_rects):
                    gy += 0.5
                    continue
                ok = True
                for fp in board.GetFootprints():
                    for p in fp.Pads():
                        px, py = pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y)
                        drill_r = pcbnew.ToMM(max(p.GetDrillSize().x, p.GetDrillSize().y)) / 2.0
                        clear = max(1.9 if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH else 1.25, drill_r + 0.85)
                        if ((px - gx) ** 2 + (py - gy) ** 2) ** 0.5 < clear:
                            ok = False
                            break
                    if not ok:
                        break
                if ok:
                    for tr in board.GetTracks():
                        if isinstance(tr, pcbnew.PCB_VIA):
                            vx, vy = pcbnew.ToMM(tr.GetPosition().x), pcbnew.ToMM(tr.GetPosition().y)
                            if ((vx - gx) ** 2 + (vy - gy) ** 2) ** 0.5 < 0.85:
                                ok = False
                                break
                        elif tr.GetNetname() != "GND":
                            sx, sy = pcbnew.ToMM(tr.GetStart().x), pcbnew.ToMM(tr.GetStart().y)
                            ex, ey = pcbnew.ToMM(tr.GetEnd().x), pcbnew.ToMM(tr.GetEnd().y)
                            if _dist_pt_seg(gx, gy, sx, sy, ex, ey) < 0.65:
                                ok = False
                                break
                if ok:
                    chosen = (round(gx, 2), round(gy, 2))
                gy += 0.5
            gx += 0.5
        if chosen is not None:
            add_via(board, net_gnd, chosen[0], chosen[1], 0.60, 0.30, locked=True)
            stitched += 1
    if stitched:
        filler.Fill(board.Zones())
        print(f"Stitched {stitched} isolated B.Cu GND island(s) to In1.Cu GND plane.")
    return stitched


def _resolve_starved_smd_gnd_thermals(board: pcbnew.BOARD, filler: pcbnew.ZONE_FILLER) -> int:
    """Clear outer-zone thermal spokes on SMD GND pads that already have a direct copper trace/via and trigger starved_thermal."""
    import json
    tmp_pcb = Path("/tmp/_switchbot_route_drc.kicad_pcb")
    tmp_drc = Path("/tmp/_switchbot_route_drc.json")
    fixed = 0
    for _ in range(3):
        board.Save(str(tmp_pcb))
        subprocess.run(
            [str(KICAD_CLI), "pcb", "drc", "--severity-all", "--format", "json", "-o", str(tmp_drc), str(tmp_pcb)],
            check=True,
            text=True,
            capture_output=True,
        )
        drc = json.loads(tmp_drc.read_text(encoding="utf-8"))
        changed = False
        for v in drc.get("violations", []):
            if v.get("severity") != "error" or v.get("type") != "starved_thermal":
                continue
            for it in v.get("items", []):
                m = re.match(r"(?:PTH\s+)?pad\s+(\S+)\s+\[GND\]\s+of\s+(\S+)", it.get("description", ""), re.IGNORECASE)
                if not m:
                    continue
                pnum, ref = m.group(1), m.group(2)
                pos = it.get("pos") or {}
                px_item, py_item = pos.get("x"), pos.get("y")
                fp = board.FindFootprintByReference(ref)
                if not fp:
                    continue
                for pad in fp.Pads():
                    if pad.GetNumber() != pnum:
                        continue
                    px, py = pcbnew.ToMM(pad.GetPosition().x), pcbnew.ToMM(pad.GetPosition().y)
                    if px_item is not None and py_item is not None and ((px - px_item) ** 2 + (py - py_item) ** 2) > 0.25:
                        continue
                    if pad.GetAttribute() == pcbnew.PAD_ATTRIB_SMD:
                        has_gnd_copper = any(
                            tr.Type() == pcbnew.PCB_TRACE_T and tr.GetLayer() == pcbnew.F_Cu and tr.GetNetname() == "GND"
                            and (
                                _dist_pt_seg(
                                    px, py,
                                    pcbnew.ToMM(tr.GetStart().x), pcbnew.ToMM(tr.GetStart().y),
                                    pcbnew.ToMM(tr.GetEnd().x), pcbnew.ToMM(tr.GetEnd().y),
                                ) < 0.85
                            )
                            for tr in board.GetTracks()
                        )
                        if has_gnd_copper and pad.GetLocalZoneConnection() != pcbnew.ZONE_CONNECTION_NONE:
                            pad.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_NONE)
                            fixed += 1
                            changed = True
                    elif pad.GetLocalZoneConnection() != pcbnew.ZONE_CONNECTION_FULL:
                        pad.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
                        fixed += 1
                        changed = True
        if not changed:
            break
        filler.Fill(board.Zones())
    for p in (tmp_pcb, tmp_drc):
        if p.exists():
            p.unlink()
    if fixed:
        print(f"Cleared redundant outer thermal spokes on {fixed} direct-traced SMD GND pad(s).")
    return fixed


def add_outer_copper_pours_and_fill(board: pcbnew.BOARD) -> None:
    """Add outer F.Cu/B.Cu GND pours (no B.Mask tinning windows in Rev C), then fill and verify 4-layer zones."""
    nets = board.GetNetsByName()
    for d in list(board.GetDrawings()):
        if isinstance(d, pcbnew.PCB_SHAPE) and d.GetLayer() == pcbnew.B_Mask:
            board.Delete(d)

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

    full_board = [(1.0, 1.0), (98.0, 1.0), (98.0, 95.0), (1.0, 95.0)]
    make_zone("GND", pcbnew.F_Cu, full_board, prio=0, clearance_mm=0.25, min_thick_mm=0.18, full_conn=False)
    make_zone("GND", pcbnew.B_Cu, full_board, prio=0, clearance_mm=0.25, min_thick_mm=0.18, full_conn=False)
    # Local F.Cu thermal copper spreaders over NCV8402ASTT1G Q1-Q10 SOT-223 drain tabs (~18mm2/ch)
    out_xs = [round(13.0 + i * 7.8, 2) for i in range(5)] + [round(52.2 + i * 7.8, 2) for i in range(5)]
    for ch, cx in enumerate(out_xs, start=1):
        dnet = f"/10-CH Low-Side Outputs/OUT_DRAIN_{ch}"
        if dnet in nets:
            make_zone(
                dnet,
                pcbnew.F_Cu,
                [(round(cx - 2.6, 2), 14.3), (round(cx + 2.6, 2), 14.3), (round(cx + 2.6, 2), 17.8), (round(cx - 2.6, 2), 17.8)],
                prio=3,
                clearance_mm=0.22,
                min_thick_mm=0.25,
                full_conn=True,
            )
    # Dedicated full-connect F.Cu GND thermal copper spreader over Q16 (BCP53-16) Collector Tab (~32 mm2)
    make_zone(
        "GND",
        pcbnew.F_Cu,
        [(93.4, 75.2), (97.8, 75.2), (97.8, 82.8), (93.4, 82.8)],
        prio=3,
        clearance_mm=0.22,
        min_thick_mm=0.25,
        full_conn=True,
    )

    filler = pcbnew.ZONE_FILLER(board)
    ok = filler.Fill(board.Zones())
    if not ok:
        raise RuntimeError("pcbnew.ZONE_FILLER.Fill failed!")
    bridged = _bridge_disconnected_3v3(board)
    if bridged:
        filler.Fill(board.Zones())
        print(f"Auto-bridged {bridged} disconnected +3V3 component(s) cleanly on B.Cu.")
    _stitch_isolated_bcu_gnd_islands(board, filler)
    _resolve_starved_smd_gnd_thermals(board, filler)

    in2_3v3_poly = None
    in2_5v_poly = None
    for z in board.Zones():
        if z.GetNetname() == "+3V3" and z.GetLayer() == pcbnew.In2_Cu:
            polys = z.GetFilledPolysList(pcbnew.In2_Cu)
            cnt = polys.OutlineCount()
            if cnt != 1:
                raise RuntimeError(f"In2.Cu +3V3 plane fragmented into {cnt} islands (expected 1)!")
            in2_3v3_poly = polys.Outline(0)
        elif z.GetNetname() == "V_5V_SYS" and z.GetLayer() == pcbnew.In2_Cu:
            polys = z.GetFilledPolysList(pcbnew.In2_Cu)
            cnt = polys.OutlineCount()
            if cnt != 1:
                raise RuntimeError(f"In2.Cu V_5V_SYS island fragmented into {cnt} islands (expected 1)!")
            in2_5v_poly = polys.Outline(0)
        elif z.GetNetname() == "GND" and z.GetLayer() == pcbnew.In1_Cu:
            cnt = z.GetFilledPolysList(pcbnew.In1_Cu).OutlineCount()
            if cnt != 1:
                raise RuntimeError(f"In1.Cu GND plane fragmented into {cnt} islands (expected 1)!")

    inner_traces = [
        tr for tr in board.GetTracks()
        if tr.Type() == pcbnew.PCB_TRACE_T and tr.GetLayer() in (pcbnew.In1_Cu, pcbnew.In2_Cu)
    ]
    if inner_traces:
        raise RuntimeError(f"Found {len(inner_traces)} trace(s) on inner plane layers In1.Cu/In2.Cu!")

    assert in2_3v3_poly is not None
    assert in2_5v_poly is not None
    vias_3v3 = [
        tr for tr in board.GetTracks()
        if isinstance(tr, pcbnew.PCB_VIA) and tr.IsLocked() and tr.GetNetname() == "+3V3"
    ]
    c13_p = next(p for p in board.FindFootprintByReference("C13").Pads() if p.GetNetname() == "+3V3")
    c13x, c13y = pcbnew.ToMM(c13_p.GetPosition().x), pcbnew.ToMM(c13_p.GetPosition().y)
    u1_p2 = next(p for p in board.FindFootprintByReference("U1").Pads() if p.GetNumber() == "2")
    p2x = pcbnew.ToMM(u1_p2.GetPosition().x)
    for label, tx, ty in (("C13", c13x, round(c13y - 1.35, 2)), ("U1.2", p2x, 37.85)):
        matches = [
            v for v in vias_3v3
            if abs(pcbnew.ToMM(v.GetPosition().x) - tx) < 0.05 and abs(pcbnew.ToMM(v.GetPosition().y) - ty) < 0.05
        ]
        if not matches:
            raise RuntimeError(f"Missing locked +3V3 via for {label} near ({tx}, {ty})")
        if not in2_3v3_poly.PointInside(matches[0].GetPosition()):
            raise RuntimeError(f"{label} +3V3 via at ({tx}, {ty}) is outside In2.Cu +3V3 Outline(0)!")

    print("Filled all 4-layer copper zones (verified 1 unbroken island each for In1.Cu GND, In2.Cu +3V3, In2.Cu V_5V_SYS; 0 inner signal traces).")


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
        "--router.autorouter.fanout_via_pad_gap=0.22",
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
    for line in res.stdout.splitlines()[-25:]:
        print("  [FR]", line)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--precheck-only", action="store_true", help="Sync netlist, pre-route copper, and save before FreeRouting")
    parser.add_argument("--import-only", action="store_true", help="Import existing switchbot.ses, restore outer pours, and fill zones")
    parser.add_argument("--passes", type=int, default=25, help="FreeRouting autoroute passes")
    parser.add_argument("--fast", action="store_true", help="Use faster iteration FreeRouting profile")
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
        dsn_txt = re.sub(r'\(clearance\s+0\.127\b', '(clearance 0.135', dsn_txt)
        dsn_txt = re.sub(r'\(clearance\s+127\b', '(clearance 135', dsn_txt)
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
