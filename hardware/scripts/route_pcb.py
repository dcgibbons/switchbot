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

    # 2. CH1..CH6 (U6..U11 BTS7004-1EPP): 12x +12V pad-15 vias, F.Cu+B.Cu parallel 15A trunks & 12x OUT vias
    for ch in range(1, 7):
        uref = f"U{5 + ch}"
        jref = f"J{2 + ch}"
        ux, uy = fp_xy(uref)
        jx, jy = fp_xy(jref)
        out_net = nets[f"/8-CH PROFET Outputs/OUT_{ch}"]

        # 3x4 = 12 +12V via grid inside pad 15 (2.65 x 4.0mm centered at ux, uy)
        for dx in (-0.80, 0.0, 0.80):
            for dy in (-1.425, -0.475, 0.475, 1.425):
                add_via(board, net_12v, ux + dx, uy + dy, 0.60, 0.30, locked=True)

        # F.Cu bridge: pins 8-10 (y=+1.95..+0.65) & 12-14 (y=-0.65..-1.95), clearing NC pin 11 right edge (ux+3.51)
        px = ux + 2.85
        bus_x = ux + 4.75  # 2.0mm track left edge at ux+3.75 -> 0.24mm clear of NC pin 11
        add_track(board, out_net, pcbnew.F_Cu, px, uy + 1.95, px, uy + 0.65, 0.45)
        add_track(board, out_net, pcbnew.F_Cu, px, uy - 0.65, px, uy - 1.95, 0.45)
        add_track(board, out_net, pcbnew.F_Cu, px, uy + 1.30, bus_x, uy + 1.30, 1.20)
        add_track(board, out_net, pcbnew.F_Cu, px, uy - 1.30, bus_x, uy - 1.30, 1.20)
        add_track(board, out_net, pcbnew.F_Cu, bus_x, uy + 1.30, bus_x, 14.5, 2.0)
        add_track(board, out_net, pcbnew.F_Cu, bus_x, 14.5, jx, 12.2, 2.5)
        add_track(board, out_net, pcbnew.F_Cu, jx, 12.2, jx, jy, 2.5)

        # 12x 0.80/0.40mm via farm stitching F.Cu and 3.0mm B.Cu trunk
        for vx in (bus_x - 0.50, bus_x + 0.50):
            for vy in (19.4, 18.4, 17.4, 16.4, 15.4):
                add_via(board, out_net, vx, vy, 0.80, 0.40, locked=True)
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

        # 5x5 = 25 +12V via array inside TO-263-7 tab (9.4 x 10.8mm centered at ux, uy+1.5=28.7)
        for dx in (-3.4, -1.7, 0.0, 1.7, 3.4):
            for dy in (-3.8, -1.9, 0.0, 1.9, 3.8):
                add_via(board, net_12v, ux + dx, uy + 1.5 + dy, 0.80, 0.40, locked=True)

        # Pins 5, 6, 7 are at ux - 3.81, ux - 2.54, ux - 1.27; y = uy - 7.65 = 19.55
        pin_y = uy - 7.65
        for px in (ux - 3.81, ux - 2.54, ux - 1.27):
            add_track(board, out_net, pcbnew.F_Cu, px, pin_y, px, 17.5, 0.70)
        # Solid F.Cu polygon bridge (17.0..20.0, 0.70mm clear of LED57/58 and 0.40mm clear of pad 4) added in add_outer_copper_pours_and_fill
        for vx in (ux - 3.81, ux - 2.95, ux - 2.10, ux - 1.27):
            for vy in (17.5, 18.5, 19.5):
                add_via(board, out_net, vx, vy, 0.80, 0.40, locked=True)
        for vx in (jx - 0.55, jx + 0.55):
            for vy in (11.2, 12.1, 13.0):
                add_via(board, out_net, vx, vy, 0.80, 0.40, locked=True)

        # 4.5mm B.Cu 30A trunk from 12-via array -> 6-via array at J9.1/J10.1 + F.Cu entry at J9.1/J10.1 (clear of LED37/38)
        cx_out = ux - 2.54
        elbow_y = 14.2
        add_track(board, out_net, pcbnew.F_Cu, jx, 12.8, jx, jy, 2.5)
        add_track(board, out_net, pcbnew.B_Cu, cx_out, 18.0, jx, elbow_y, 4.5)
        add_track(board, out_net, pcbnew.B_Cu, jx, elbow_y, jx, jy, 4.5)

    # 4. 12V RGBW 10A feed: F3.2 -> J15.1 on B.Cu (dynamically read from pad coordinates)
    rgbw_12v = nets["/Jeep JK CAN-IHS & RGB Shows/V_12V_RGBW"]
    f3_fp = board.FindFootprintByReference("F3")
    j15_fp = board.FindFootprintByReference("J15")
    f3_out_pts = sorted(
        [(pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y))
         for p in f3_fp.Pads() if p.GetNumber() == "2"]
    )
    j15_p1 = next(p for p in j15_fp.Pads() if p.GetNumber() == "1")
    j15_x, j15_y = pcbnew.ToMM(j15_p1.GetPosition().x), pcbnew.ToMM(j15_p1.GetPosition().y)
    if len(f3_out_pts) >= 2:
        add_track(board, rgbw_12v, pcbnew.B_Cu, f3_out_pts[0][0], f3_out_pts[0][1], f3_out_pts[-1][0], f3_out_pts[-1][1], 2.0)
    fx, fy = f3_out_pts[-1]
    dog_x = fx + 3.0  # 104.6: >=0.61mm clear of F3.1 pad (102.99) and >=2.05mm clear of Q1 vias (108.0)
    bend_y = 89.0
    diag_x = dog_x + (j15_y - bend_y)  # 110.2 -> horizontal into J15.1 (116.0, 94.6)
    add_track(board, rgbw_12v, pcbnew.B_Cu, fx, fy, dog_x, fy, 2.0)
    add_track(board, rgbw_12v, pcbnew.B_Cu, dog_x, fy, dog_x, bend_y, 2.0)
    add_track(board, rgbw_12v, pcbnew.B_Cu, dog_x, bend_y, diag_x, j15_y, 2.0)
    add_track(board, rgbw_12v, pcbnew.B_Cu, diag_x, j15_y, j15_x, j15_y, 2.0)

    # 5. F3.1 (+12V) 10A feed on B.Cu (1oz + B.Mask tinning; 2.5mm straight up open x=94.8 aisle into B.Cu +12V bus bar)
    f3_in_pts = sorted(
        [(pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y))
         for p in f3_fp.Pads() if p.GetNumber() == "1"]
    )
    if len(f3_in_pts) >= 2:
        add_track(board, net_12v, pcbnew.B_Cu, f3_in_pts[0][0], f3_in_pts[0][1], f3_in_pts[-1][0], f3_in_pts[-1][1], 2.0)
    fx_in, fy_in = f3_in_pts[0]
    aisle_x = 94.8
    turn_y = fy_in - abs(fx_in - aisle_x)
    add_track(board, net_12v, pcbnew.B_Cu, fx_in, fy_in, aisle_x, turn_y, 2.5)
    add_track(board, net_12v, pcbnew.B_Cu, aisle_x, turn_y, aisle_x, 30.0, 2.5)

    # 6. RGBW R/G/B/W drains on F.Cu (1.0mm Q1..Q4->J15.2..5 + 0.60mm D32..D35 anode->drain)
    j15_pad_x = {p.GetNumber(): pcbnew.ToMM(p.GetPosition().x) for p in j15_fp.Pads()}
    for dref, qref, net_name, jpad, bend_y_drain in (
        ("D32", "Q1", "/Jeep JK CAN-IHS & RGB Shows/RGBW_R_N", "2", 91.3),
        ("D33", "Q2", "/Jeep JK CAN-IHS & RGB Shows/RGBW_G_N", "3", 89.0),
        ("D34", "Q3", "/Jeep JK CAN-IHS & RGB Shows/RGBW_B_N", "4", None),
        ("D35", "Q4", "/Jeep JK CAN-IHS & RGB Shows/RGBW_W_N", "5", None),
    ):
        dnet = nets[net_name]
        qx, qy = fp_xy(qref)
        dx = qx + 2.50
        jx_pin = j15_pad_x[jpad]
        d_fp = board.FindFootprintByReference(dref)
        ap = next(p for p in d_fp.Pads() if p.GetNumber() == "2")
        ax, ay = pcbnew.ToMM(ap.GetPosition().x), pcbnew.ToMM(ap.GetPosition().y)
        add_track(board, dnet, pcbnew.F_Cu, ax, ay, qx + 3.30, ay, 0.50)
        add_track(board, dnet, pcbnew.F_Cu, qx + 3.30, ay, qx + 3.70, ay + 0.40, 0.50)
        add_track(board, dnet, pcbnew.F_Cu, qx + 3.70, ay + 0.40, qx + 3.70, qy - 3.10, 0.50)
        add_track(board, dnet, pcbnew.F_Cu, qx + 3.70, qy - 3.10, dx, qy - 1.90, 0.50)
        add_track(board, dnet, pcbnew.F_Cu, dx, qy - 1.90, dx, qy + 1.90, 1.0)
        if bend_y_drain is not None:
            dy1 = bend_y_drain - (qy + 1.90)
            dy2 = j15_y - bend_y_drain
            add_track(board, dnet, pcbnew.F_Cu, dx, qy + 1.90, dx + dy1, bend_y_drain, 1.0)
            add_track(board, dnet, pcbnew.F_Cu, dx + dy1, bend_y_drain, jx_pin - dy2, bend_y_drain, 1.0)
            add_track(board, dnet, pcbnew.F_Cu, jx_pin - dy2, bend_y_drain, jx_pin, j15_y, 1.0)
        else:
            diag_y = j15_y - abs(jx_pin - dx)
            add_track(board, dnet, pcbnew.F_Cu, dx, qy + 1.90, dx, diag_y, 1.0)
            add_track(board, dnet, pcbnew.F_Cu, dx, diag_y, jx_pin, j15_y, 1.0)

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

    # 8. U1 (ESP32-S3) low-inductance +3V3 power via directly into In2.Cu +3V3 plane
    u1_fp = board.FindFootprintByReference("U1")
    u1_p2 = next(p for p in u1_fp.Pads() if p.GetNumber() == "2")
    p2x, p2y = pcbnew.ToMM(u1_p2.GetPosition().x), pcbnew.ToMM(u1_p2.GetPosition().y)
    net_3v3 = nets["+3V3"]
    add_via(board, net_3v3, p2x, p2y - 1.45, 0.60, 0.30, locked=True)
    add_track(board, net_3v3, pcbnew.F_Cu, p2x, p2y, p2x, p2y - 1.45, 0.50)

    print("Pre-routed and locked 100A/+12V, CH1..CH8, 12V RGBW trunks, and U1 +3V3 feed.")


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
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        z.SetThermalReliefGap(mm(0.3))
        z.SetThermalReliefSpokeWidth(mm(0.3))
        poly = z.Outline()
        poly.NewOutline()
        for x, y in pts:
            poly.Append(mm(x), mm(y))
        board.Add(z)

    # Solid unbroken GND plane on In1.Cu + full pad connection for low-inductance via return
    make_zone("GND", pcbnew.In1_Cu, [(1.0, 1.0), (149.0, 1.0), (149.0, 99.0), (1.0, 99.0)], prio=0, clearance_mm=0.22, min_thick_mm=0.22, full_conn=True)
    # In2.Cu +12V top high-current plane & +3V3 digital core island
    make_zone("+12V", pcbnew.In2_Cu, [(2.0, 2.0), (148.0, 2.0), (148.0, 41.0), (2.0, 41.0)], prio=1, clearance_mm=0.28, min_thick_mm=0.35, full_conn=True)
    make_zone("+3V3", pcbnew.In2_Cu, [(44.0, 42.0), (140.5, 42.0), (140.5, 88.0), (44.0, 88.0)], prio=1, clearance_mm=0.22, min_thick_mm=0.25, full_conn=True)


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

    # Also block B.Cu +12V bus bar region (y=20.0..32.5, x=24..145)
    block_box(24.0, 20.0, 145.0, 32.5)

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
    """Connect PowerPAD vias solidly, clamp trace/via constraints, trim In2.Cu dangling stubs, and bridge +3V3."""
    for ref, pnum in (("U2", "9"), ("U3", "9"), ("U4", "7"), ("J16", "A1"), ("J16", "A12"), ("J16", "B1"), ("J16", "B12")):
        fp = board.FindFootprintByReference(ref)
        if not fp:
            continue
        for pad in fp.Pads():
            if pad.GetNumber() == pnum:
                pad.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)

    widened = 0
    vias_fixed = 0
    min_w = mm(0.15)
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

    # Iteratively trim dangling +3V3 In2.Cu stubs (In2.Cu already carries the +3V3 zone)
    via_pts = {(t.GetPosition().x, t.GetPosition().y) for t in board.GetTracks() if isinstance(t, pcbnew.PCB_VIA)}
    trimmed = 0
    while True:
        end_counts: Dict[Tuple[int, int], int] = {}
        in2_3v3 = [
            tr for tr in board.GetTracks()
            if tr.Type() == pcbnew.PCB_TRACE_T and tr.GetNetname() == "+3V3" and tr.GetLayer() == pcbnew.In2_Cu
        ]
        for tr in in2_3v3:
            for p in (tr.GetStart(), tr.GetEnd()):
                k = (p.x, p.y)
                end_counts[k] = end_counts.get(k, 0) + 1
        deleted_any = False
        for tr in in2_3v3:
            s, e = tr.GetStart(), tr.GetEnd()
            if (end_counts.get((s.x, s.y), 0) == 1 and (s.x, s.y) not in via_pts) or (
                end_counts.get((e.x, e.y), 0) == 1 and (e.x, e.y) not in via_pts
            ):
                board.Delete(tr)
                trimmed += 1
                deleted_any = True
        if not deleted_any:
            break

    print(f"Post-SES cleanup: thermal full connect, widened {widened} traces, fixed {vias_fixed} vias, trimmed {trimmed} stubs.")


def add_high_current_bmask_openings(board: pcbnew.BOARD) -> None:
    """Expose B.Mask windows over B.Cu +12V bus bar and high-current trunks for optional solder/wire tinning."""
    for d in list(board.GetDrawings()):
        if isinstance(d, pcbnew.PCB_SHAPE) and d.GetLayer() == pcbnew.B_Mask:
            board.Delete(d)

    def fp_xy(ref: str) -> Tuple[float, float]:
        pos = board.FindFootprintByReference(ref).GetPosition()
        return pcbnew.ToMM(pos.x), pcbnew.ToMM(pos.y)

    def add_bmask_seg(x0: float, y0: float, x1: float, y1: float, width_mm: float) -> None:
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetLayer(pcbnew.B_Mask)
        s.SetStart(pcbnew.VECTOR2I(mm(x0), mm(y0)))
        s.SetEnd(pcbnew.VECTOR2I(mm(x1), mm(y1)))
        s.SetWidth(mm(width_mm))
        board.Add(s)

    # 1. B.Cu +12V bus bar opening (deflated 0.55mm inside filled zone so zero non-+12V vias/tracks are exposed)
    bus_islands = 0
    for z in board.Zones():
        if z.GetLayer() == pcbnew.B_Cu and z.GetNetname() == "+12V":
            ps = pcbnew.SHAPE_POLY_SET(z.GetFilledPolysList(pcbnew.B_Cu))
            ps.Deflate(mm(0.55), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, mm(0.05))
            ps.Fracture()
            for i in range(ps.OutlineCount()):
                outline = ps.Outline(i)
                if outline.Area() / 1e12 < 15.0:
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
        add_bmask_seg(ux - 2.54, 17.5, jx, 14.2, 3.5)
        add_bmask_seg(jx, 14.2, jx, 10.0, 3.5)

    # 4. F3.1 (+12V) 2.5mm B.Cu vertical aisle at x=94.8
    add_bmask_seg(94.8, 78.6, 94.8, 31.2, 1.6)

    # 5. V_12V_RGBW 2.0mm B.Cu trunk from F3.2 -> J15.1
    f3_fp = board.FindFootprintByReference("F3")
    j15_fp = board.FindFootprintByReference("J15")
    f3_out_pts = sorted(
        [(pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y))
         for p in f3_fp.Pads() if p.GetNumber() == "2"]
    )
    j15_p1 = next(p for p in j15_fp.Pads() if p.GetNumber() == "1")
    j15_x, j15_y = pcbnew.ToMM(j15_p1.GetPosition().x), pcbnew.ToMM(j15_p1.GetPosition().y)
    fx, fy = f3_out_pts[-1]
    dog_x = fx + 3.0
    bend_y = 89.0
    diag_x = dog_x + (j15_y - bend_y)
    add_bmask_seg(dog_x, fy + 1.0, dog_x, bend_y, 1.2)
    add_bmask_seg(dog_x, bend_y, diag_x, j15_y, 1.2)
    add_bmask_seg(diag_x, j15_y, j15_x - 2.2, j15_y, 1.2)

    print(f"Added B.Mask solder-tinning openings ({bus_islands} +12V bus islands + CH1..8/RGBW trunks).")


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
        z.SetThermalReliefGap(mm(0.25))
        z.SetThermalReliefSpokeWidth(mm(0.25))
        poly = z.Outline()
        poly.NewOutline()
        for x, y in pts:
            poly.Append(mm(x), mm(y))
        board.Add(z)

    full_board = [(1.0, 1.0), (149.0, 1.0), (149.0, 99.0), (1.0, 99.0)]
    make_zone("GND", pcbnew.F_Cu, full_board, prio=0, clearance_mm=0.25, min_thick_mm=0.25, full_conn=False)
    make_zone("GND", pcbnew.B_Cu, full_board, prio=0, clearance_mm=0.25, min_thick_mm=0.25, full_conn=False)

    # B.Cu +12V high-current bus bar linking J1 (16,15), D1.1 (29,26.4), and U6..U13 thermal vias (y=21.7..32.9)
    # Steps south around D1.2 GND pad (y<=20.85), stays clear of J2 M6 GND stud (16,31) & CH1..8 output trunks (<=19.4),
    # and extends down to y=34.4 under U12/U13 so all 25 tab vias per channel sit inside the bus bar.
    bus_bar_pts = [
        (7.0, 6.0),
        (24.5, 6.0),
        (24.5, 22.0),
        (31.5, 22.0),
        (31.5, 20.8),
        (144.0, 20.8),
        (144.0, 34.4),
        (112.0, 34.4),
        (112.0, 32.0),
        (24.5, 32.0),
        (24.5, 23.0),
        (7.0, 23.0),
    ]
    make_zone("+12V", pcbnew.B_Cu, bus_bar_pts, prio=2, clearance_mm=0.30, min_thick_mm=0.40, full_conn=True)

    # Solid F.Cu copper bridges over CH7 (U12) and CH8 (U13) pins 5-7 & 12-via farm (0.70mm clear of LED57/58, 0.40mm clear of pad 4)
    for ch, uref in ((7, "U12"), (8, "U13")):
        pos = board.FindFootprintByReference(uref).GetPosition()
        ux = pcbnew.ToMM(pos.x)
        out_pts = [(ux - 4.25, 17.0), (ux - 0.80, 17.0), (ux - 0.80, 20.0), (ux - 4.25, 20.0)]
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
    print("Filled all 4-layer copper zones (including B.Cu +12V bus bar + B.Mask tinning openings).")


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
