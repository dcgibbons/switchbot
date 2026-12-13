#!/usr/bin/env python3
"""Zone-aware automated PCB floorplanner, placer, and 4-layer copper zone generator for SwitchBot v1.0 Rev C."""

from __future__ import annotations
import math
import re
import uuid
from pathlib import Path
from typing import Dict, List, Optional, Tuple

HW_DIR = Path(__file__).resolve().parent.parent
PCB_PATH = HW_DIR / "switchbot.kicad_pcb"
LOCAL_FP_ROOT = HW_DIR / "lib"
KICAD_FP_ROOT = Path("/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints")
NS = uuid.UUID("8a4c9d20-5e1b-4c3a-9f2e-202612100001")

_CANON_PAD_CACHE: Dict[str, List[Tuple[str, float, float, float]]] = {}


def iter_sexp_blocks(txt: str, prefix: str) -> List[Tuple[int, int, str]]:
    """Return (start, end, slice) for each balanced S-expression starting with `prefix`."""
    out: List[Tuple[int, int, str]] = []
    i = 0
    n = len(txt)
    while True:
        idx = txt.find(prefix, i)
        if idx == -1:
            break
        depth = 0
        j = idx
        in_str = False
        esc = False
        while j < n:
            ch = txt[j]
            if esc:
                esc = False
            elif in_str:
                if ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            else:
                if ch == '"':
                    in_str = True
                elif ch == "(":
                    depth += 1
                elif ch == ")":
                    depth -= 1
                    if depth == 0:
                        out.append((idx, j + 1, txt[idx : j + 1]))
                        break
            j += 1
        i = j + 1
    return out


def parse_pad_info(pad_block: str) -> Tuple[str, float, float, float]:
    m_num = re.match(r'\(pad\s+"([^"]*)"', pad_block)
    pad_num = m_num.group(1) if m_num else ""
    m_at = re.search(r'\(at\s+([-\d.]+)\s+([-\d.]+)(?:\s+([-\d.]+))?\)', pad_block)
    if not m_at:
        raise RuntimeError(f"Could not parse pad (at ...) in block: {pad_block[:120]}")
    px = float(m_at.group(1))
    py = float(m_at.group(2))
    ang = float(m_at.group(3)) if m_at.group(3) else 0.0
    return pad_num, px, py, ang


def get_canonical_pads(fp_id: str) -> List[Tuple[str, float, float, float]]:
    """Load canonical (pad_num, px, py, default_angle) directly from local or KiCad .kicad_mod library."""
    if fp_id not in _CANON_PAD_CACHE:
        lib, name = fp_id.split(":", 1)
        local_mod = LOCAL_FP_ROOT / f"{lib}.pretty" / f"{name}.kicad_mod"
        mod_path = local_mod if local_mod.exists() else (KICAD_FP_ROOT / f"{lib}.pretty" / f"{name}.kicad_mod")
        if not mod_path.exists():
            raise RuntimeError(f"Missing canonical footprint library file: {mod_path}")
        mod_txt = mod_path.read_text(encoding="utf-8")
        _CANON_PAD_CACHE[fp_id] = [parse_pad_info(p) for _, _, p in iter_sexp_blocks(mod_txt, "(pad ")]
    return _CANON_PAD_CACHE[fp_id]


def format_angle(deg: float) -> Optional[str]:
    norm = round(deg % 360.0, 4)
    if norm < 1e-4 or abs(norm - 360.0) < 1e-4:
        return None
    if abs(norm - round(norm)) < 1e-4:
        return str(int(round(norm)))
    return f"{norm:.4f}".rstrip("0").rstrip(".")


BOARD_W = 126.0
BOARD_H = 72.0
MARGIN = 1.5
PAD_GAP = 0.35  # extra courtyard safety gap


def uid(tag: str) -> str:
    return str(uuid.uuid5(NS, tag))


def rotate_pt(x: float, y: float, rot_deg: float) -> Tuple[float, float]:
    """KiCad PCB rotation (+rot is CCW in standard math -> rx = x*cos + y*sin, ry = -x*sin + y*cos)."""
    a = math.radians(rot_deg % 360)
    c, s = round(math.cos(a), 12), round(math.sin(a), 12)
    return x * c + y * s, -x * s + y * c


def extract_crtyd_local_pts(block: str) -> List[Tuple[float, float]]:
    cy = re.findall(r'\(fp_(?:line|rect|poly|circle).*?\(layer "F\.CrtYd"\)', block, re.S)
    pts: List[Tuple[float, float]] = []
    for c in cy:
        if c.startswith("(fp_circle"):
            mc = re.search(r'\(center\s+([-\d.]+)\s+([-\d.]+)\)', c)
            me = re.search(r'\(end\s+([-\d.]+)\s+([-\d.]+)\)', c)
            if mc and me:
                cx, cy_pt = float(mc.group(1)), float(mc.group(2))
                ex, ey_pt = float(me.group(1)), float(me.group(2))
                r = math.hypot(ex - cx, ey_pt - cy_pt)
                pts.extend([(cx - r, cy_pt - r), (cx + r, cy_pt + r)])
                continue
        pts += [(float(x), float(y)) for x, y in re.findall(r'\((?:start|end|xy)\s+([-\d.]+)\s+([-\d.]+)', c)]
    if not pts:
        for m in re.finditer(r'\(pad .*?\(at\s+([-\d.]+)\s+([-\d.]+)(?:\s+[-\d.]+)?\).*?\(size\s+([-\d.]+)\s+([-\d.]+)\)', block, re.S):
            px, py, sw, sh = float(m.group(1)), float(m.group(2)), float(m.group(3)), float(m.group(4))
            pts.extend([
                (px - sw / 2 - 0.3, py - sh / 2 - 0.3),
                (px + sw / 2 + 0.3, py + sh / 2 + 0.3),
            ])
    return pts


def extract_pad_local_boxes(block: str) -> List[Tuple[float, float, float, float]]:
    boxes = []
    for m in re.finditer(r'\(pad .*?\(at\s+([-\d.]+)\s+([-\d.]+)(?:\s+[-\d.]+)?\).*?\(size\s+([-\d.]+)\s+([-\d.]+)\)', block, re.S):
        px, py, sw, sh = float(m.group(1)), float(m.group(2)), float(m.group(3)), float(m.group(4))
        boxes.append((px - sw / 2, py - sh / 2, px + sw / 2, py + sh / 2))
    return boxes


def bbox_at(pts: List[Tuple[float, float]], sx: float, sy: float, rot: float) -> Tuple[float, float, float, float]:
    rpts = [rotate_pt(x, y, rot) for x, y in pts]
    xs = [sx + p[0] for p in rpts]
    ys = [sy + p[1] for p in rpts]
    return min(xs), min(ys), max(xs), max(ys)


def pads_bbox_at(pad_boxes: List[Tuple[float, float, float, float]], sx: float, sy: float, rot: float) -> Tuple[float, float, float, float]:
    pts = []
    for x0, y0, x1, y1 in pad_boxes:
        pts.extend([(x0, y0), (x1, y0), (x0, y1), (x1, y1)])
    return bbox_at(pts, sx, sy, rot)


def rects_overlap(a: Tuple[float, float, float, float], b: Tuple[float, float, float, float], gap: float = PAD_GAP) -> bool:
    return not (a[2] + gap <= b[0] or b[2] + gap <= a[0] or a[3] + gap <= b[1] or b[3] + gap <= a[1])


class FootprintInfo:
    def __init__(self, idx: int, ref: str, val: str, fp: str, block: str):
        self.idx = idx
        self.ref = ref
        self.val = val
        self.fp = fp
        self.block = block
        self.crtyd_pts = extract_crtyd_local_pts(block)
        self.pad_boxes = extract_pad_local_boxes(block)
        m_at = re.search(r'\n\t\t\(at\s+([-\d.]+)\s+([-\d.]+)(?:\s+([-\d.]+))?\)', block)
        self.x = float(m_at.group(1)) if m_at else 0.0
        self.y = float(m_at.group(2)) if m_at else 0.0
        self.rot = float(m_at.group(3)) if (m_at and m_at.group(3)) else 0.0


class Placer:
    def __init__(self, infos: Dict[str, FootprintInfo]):
        self.infos = infos
        self.placed_boxes: Dict[str, List[Tuple[float, float, float, float]]] = {}

    def boxes_for(self, ref: str, x: float, y: float, rot: float) -> List[Tuple[float, float, float, float]]:
        if ref == "U1" and round(rot % 360) == 270:
            return [
                (x - 13.47, y - 9.77, x + 6.78, y + 9.78),
                (x + 6.72, y - 24.02, x + 27.78, y + 24.03),
            ]
        return [bbox_at(self.infos[ref].crtyd_pts, x, y, rot)]

    def collides(self, ref: str, boxes: List[Tuple[float, float, float, float]], allow_rf_margin: bool = False) -> Optional[str]:
        if not allow_rf_margin:
            pbox = pads_bbox_at(self.infos[ref].pad_boxes, self.infos[ref].x, self.infos[ref].y, self.infos[ref].rot) if self.infos[ref].pad_boxes else boxes[0]
            if pbox[0] < 1.0 or pbox[1] < 1.0 or pbox[2] > BOARD_W - 1.0 or pbox[3] > BOARD_H - 1.0:
                return "BOARD_EDGE"
        for box in boxes:
            for oref, oboxes in self.placed_boxes.items():
                if oref == ref:
                    continue
                is_u1_hole = (ref == "U1" and oref.startswith("H")) or (oref == "U1" and ref.startswith("H"))
                pair_gap = 0.0 if is_u1_hole else PAD_GAP
                for obox in oboxes:
                    if rects_overlap(box, obox, gap=pair_gap):
                        return oref
        return None

    def place_exact(self, ref: str, x: float, y: float, rot: float = 0.0, allow_edge_crtyd: bool = False) -> None:
        info = self.infos[ref]
        info.x, info.y, info.rot = round(x, 3), round(y, 3), rot % 360
        boxes = self.boxes_for(ref, info.x, info.y, info.rot)
        hit = self.collides(ref, boxes, allow_rf_margin=allow_edge_crtyd)
        if hit:
            pbox = pads_bbox_at(info.pad_boxes, info.x, info.y, info.rot) if info.pad_boxes else boxes[0]
            if hit == "BOARD_EDGE" or pbox[0] < 0.8 or pbox[1] < 0.8 or pbox[2] > BOARD_W - 0.8 or pbox[3] > BOARD_H - 0.8:
                raise RuntimeError(f"Edge collision placing {ref} at ({x}, {y}, rot={rot}): pbox={pbox}, boxes={boxes}")
            if hit != "BOARD_EDGE":
                raise RuntimeError(f"Courtyard collision placing {ref} at ({x}, {y}, rot={rot}) with {hit}: {boxes} vs {self.placed_boxes[hit]}")
        self.placed_boxes[ref] = boxes

    def pack_into_zones(
        self,
        refs: List[str],
        zones: List[Tuple[float, float, float, float]],
        rot_choices: Tuple[float, ...] = (0.0, 90.0),
        step: float = 0.5,
    ) -> None:
        for ref in refs:
            info = self.infos[ref]
            placed = False
            for x0, y0, x1, y1 in zones:
                for rot in rot_choices:
                    lb = bbox_at(info.crtyd_pts, 0.0, 0.0, rot)
                    y = y0 - lb[1]
                    while y + lb[3] <= y1 + 0.01:
                        x = x0 - lb[0]
                        while x + lb[2] <= x1 + 0.01:
                            info.x, info.y, info.rot = round(x, 3), round(y, 3), rot
                            boxes = self.boxes_for(ref, info.x, info.y, rot)
                            if self.collides(ref, boxes) is None:
                                self.placed_boxes[ref] = boxes
                                placed = True
                                break
                            x += step
                        if placed:
                            break
                        y += step
                    if placed:
                        break
                if placed:
                    break
            if not placed:
                raise RuntimeError(f"Could not pack {ref} ({info.val}, {info.fp}) into zones {zones}")

    def pack_into_zone(
        self,
        refs: List[str],
        zone: Tuple[float, float, float, float],
        rot_choices: Tuple[float, ...] = (0.0, 90.0),
        step: float = 0.5,
    ) -> None:
        self.pack_into_zones(refs, [zone], rot_choices=rot_choices, step=step)


def build_floorplan(infos: Dict[str, FootprintInfo]) -> Placer:
    p = Placer(infos)

    # ==========================================================================
    # PHASE A: Place ALL anchor components (126.0 x 72.0 mm Rev C Envelope)
    # ==========================================================================
    # 0. M3 mounting holes (symmetric 4.5 mm corner inset -> 117.0 x 63.0 mm grid for 3D-printed ASA case)
    for href, hx, hy in [
        ("H1", 4.5, 4.5),
        ("H2", 121.5, 4.5),
        ("H3", 4.5, 67.5),
        ("H4", 121.5, 67.5),
    ]:
        p.place_exact(href, hx, hy, 0.0)

    # 1. Right RF Zone: U1 (ESP32-S3-WROOM-1-N8, rot=270, antenna flush at x=126.0)
    p.place_exact("U1", 113.25, 36.0, 270.0, allow_edge_crtyd=True)
    # Bypass caps & EN RC network right above U1.2 (+3V3) and U1.3 (EN)
    p.place_exact("C31", 115.6, 23.2, 90.0)
    p.place_exact("C32", 113.4, 23.2, 90.0)
    p.place_exact("C33", 111.5, 23.2, 90.0)
    p.place_exact("C34", 109.5, 23.2, 90.0)
    p.place_exact("R32", 107.6, 23.2, 90.0)

    # 2. Top Edge Pluggable Outputs (J3 OUT1..5+GND, J4 OUT6..10+GND) & 10-CH Low-Side Array
    p.place_exact("J3", 23.0, 9.45, 0.0, allow_edge_crtyd=True)   # crtyd x=[19.15..41.86], y=[0.00..10.96]
    p.place_exact("J4", 63.0, 9.45, 0.0, allow_edge_crtyd=True)   # crtyd x=[59.15..81.86], y=[0.00..10.96]

    out_xs = [round(18.0 + i * 6.2, 2) for i in range(5)] + [round(58.0 + i * 6.2, 2) for i in range(5)]
    for idx, cx in enumerate(out_xs):
        ch = idx + 1
        base_r = 43 + idx * 3
        p.place_exact(f"D{18 + ch}", cx, 15.7, 270.0)          # SMAJ33A cathode UP toward J3/J4
        p.place_exact(f"Q{ch}", cx, 21.5, 90.0)                # CJ2310 drain UP toward SMAJ33A/J3; gate/source DOWN
        p.place_exact(f"LED{32 + ch}", cx, 24.8, 0.0)          # Green HW-truth ON LED row
        p.place_exact(f"R{base_r}", round(cx - 1.95, 2), 27.7, 90.0)     # R_g (100R)
        p.place_exact(f"R{base_r + 1}", cx, 27.7, 90.0)                  # R_pd (100k)
        p.place_exact(f"R{base_r + 2}", round(cx + 1.95, 2), 27.7, 90.0) # R_led (1k)

    # Status LEDs (PWR, CAN, HB) top-right bay
    for idx, (lref, rref) in enumerate([("LED29", "R11"), ("LED31", "R41"), ("LED32", "R42")]):
        lx = 95.0 + idx * 4.5
        p.place_exact(lref, lx, 14.5, 0.0)
        p.place_exact(rref, lx, 17.5, 0.0)

    # 3. Left Edge: USB-C (J16)
    p.place_exact("J16", 3.8, 36.0, 270.0, allow_edge_crtyd=True)
    p.place_exact("R6", 11.8, 33.4, 0.0)
    p.place_exact("R7", 11.8, 35.6, 0.0)
    p.place_exact("D14", 12.2, 38.6, 0.0)
    p.place_exact("D37", 13.0, 42.6, 0.0)

    # 4. Bottom Edge Pluggable Headers (Molex Micro-Fit 3.0 R/A, mating face DOWN at y=71.47)
    p.place_exact("J1", 17.5, 62.55, 180.0, allow_edge_crtyd=True)    # crtyd x=[10.64..21.35], y=[61.04..72.00]
    p.place_exact("J11", 63.0, 62.55, 180.0, allow_edge_crtyd=True)   # crtyd x=[32.14..66.85], y=[61.04..72.00]
    p.place_exact("J12", 84.5, 62.55, 180.0, allow_edge_crtyd=True)   # crtyd x=[74.64..88.35], y=[61.04..72.00]
    p.place_exact("J13", 109.0, 62.55, 180.0, allow_edge_crtyd=True)  # crtyd x=[96.14..112.85], y=[61.04..72.00]

    # 5. Power Entry & Buck Converter Tree (J1 -> F1 -> D1 -> D31 -> C1..C5 -> U2 -> L1 -> D36 -> U3 -> L2)
    p.place_exact("F1", 17.5, 57.4, 90.0)
    p.place_exact("D1", 13.0, 49.8, 90.0)
    p.place_exact("D31", 24.0, 55.8, 180.0)
    p.place_exact("C1", 23.6, 47.2, 0.0)
    p.place_exact("C2", 21.5, 39.8, 0.0)
    p.place_exact("C3", 21.5, 36.8, 0.0)
    p.place_exact("C4", 25.5, 35.4, 90.0)
    p.place_exact("C5", 28.4, 34.8, 90.0)   # C5.2 GND & C5.1 VIN align directly with U2.1 & U2.2
    p.place_exact("U2", 34.0, 35.8, 0.0)
    p.place_exact("R3", 31.2, 31.1, 90.0)
    p.place_exact("C7", 33.2, 31.1, 90.0)
    p.place_exact("C6", 35.2, 31.1, 90.0)
    p.place_exact("R1", 39.2, 30.3, 0.0)
    p.place_exact("R2", 42.6, 30.3, 0.0)
    p.place_exact("L1", 42.0, 35.1, 0.0)    # < 4mm from U2.8 (0 vias)
    p.place_exact("C8", 32.2, 41.5, 0.0)
    p.place_exact("C9", 36.1, 41.5, 0.0)
    p.place_exact("D36", 42.0, 41.7, 0.0)
    p.place_exact("C12", 33.0, 45.3, 0.0)
    p.place_exact("U3", 38.0, 45.6, 180.0)  # U3.3 LX faces RIGHT toward L2
    p.place_exact("L2", 43.2, 46.2, 0.0)    # < 3mm from U3.3
    p.place_exact("C13", 48.2, 46.0, 0.0)
    p.place_exact("C14", 48.2, 42.2, 0.0)
    p.place_exact("R4", 48.2, 38.6, 0.0)
    p.place_exact("R5", 48.2, 36.2, 0.0)

    # VBATT_SENSE (R8/R9/C22) & Switched Bias (Q11/R31/C11) & TEMP_SENSE (D16/R10/RT1/C23)
    p.place_exact("C22", 18.6, 30.8, 0.0)
    p.place_exact("R8", 22.0, 30.8, 0.0)
    p.place_exact("R9", 25.4, 30.8, 0.0)
    p.place_exact("Q11", 50.0, 32.4, 0.0)
    p.place_exact("R31", 54.0, 31.6, 0.0)
    p.place_exact("C11", 54.0, 33.8, 0.0)
    p.place_exact("RT1", 89.2, 14.5, 90.0)
    p.place_exact("D16", 89.2, 19.5, 0.0)
    p.place_exact("R10", 89.2, 23.0, 0.0)
    p.place_exact("C23", 89.2, 25.4, 0.0)

    # 6. Universal Inputs Protection & Conditioning above J11 (pins 9..1 L-to-R -> D11..D3, D72..D56)
    for idx, tvs_ref in enumerate(["D11", "D10", "D9", "D8", "D7", "D6", "D5", "D4", "D3"]):
        tx = round(31.4 + idx * 4.05, 2)
        p.place_exact(tvs_ref, tx, 56.2, 90.0)
    for idx, clamp_ref in enumerate(["D72", "D63", "D62", "D61", "D60", "D59", "D58", "D57", "D56"]):
        rx = round(31.4 + idx * 4.25, 2)
        p.place_exact(clamp_ref, rx, 50.6, 0.0)

    # 7. CAN-IHS above J12 (x=71..89, y=44..59.5)
    p.place_exact("D15", 76.0, 57.0, 0.0)
    p.place_exact("L3", 82.5, 57.0, 0.0)
    p.place_exact("R107", 73.8, 53.2, 0.0)
    p.place_exact("R108", 77.4, 53.2, 0.0)
    p.place_exact("C49", 81.2, 53.2, 0.0)
    p.place_exact("JP1", 86.2, 50.2, 0.0)
    p.place_exact("U14", 78.0, 46.6, 0.0)
    p.place_exact("C58", 72.4, 46.6, 90.0)  # < 3mm from U14.3 (V_5V_SYS)
    p.place_exact("C59", 83.6, 46.6, 90.0)  # < 3mm from U14.5 (+3V3)

    # 8. Dual 5V Addr RGB above J13 (x=91..114, y=46..59.5)
    p.place_exact("D12", 100.0, 56.8, 0.0)
    p.place_exact("R111", 96.0, 53.2, 0.0)
    p.place_exact("R112", 101.0, 53.2, 0.0)
    p.place_exact("U19", 95.5, 49.2, 0.0)
    p.place_exact("U20", 101.5, 49.2, 0.0)
    p.place_exact("C50", 106.5, 49.2, 90.0)
    p.place_exact("C51", 109.0, 49.2, 90.0)
    p.place_exact("Q12", 107.2, 55.2, 0.0)  # RGB_OE_N 3.3V -> 5.17V shifter

    # 9. MCU Core, Switches, Input MUX (U15), Wake Comparator (U25) & Sziklai V_ADC_CLAMP (Q13-Q15)
    p.place_exact("SW2", 93.5, 33.5, 90.0)  # RESET
    p.place_exact("SW1", 93.5, 42.5, 90.0)  # BOOT
    p.place_exact("U15", 61.5, 37.8, 0.0)
    p.place_exact("C37", 67.2, 34.0, 90.0)
    p.place_exact("U25", 68.2, 42.6, 0.0)
    p.place_exact("C45", 68.2, 38.4, 0.0)
    p.place_exact("D73", 68.2, 46.4, 0.0)   # BAT54S clamp on U25.3
    p.place_exact("Q13", 58.2, 46.4, 0.0)   # SS8550 active clamp
    p.place_exact("Q14", 53.2, 46.4, 0.0)   # SS8050 shunt driver
    p.place_exact("Q15", 63.2, 46.4, 0.0)   # SS8550 diode-matched temp-comp ref

    # ==========================================================================
    # PHASE B: Auto-pack MCU passives & Input conditioning/dividers cleanly
    # ==========================================================================
    # MCU boot/MUX/RGB resistors (R33..R40) + RGB OE shifter resistors (R109, R110)
    p.pack_into_zones(
        [f"R{i}" for i in range(33, 41)],
        [(71.5, 30.0, 89.5, 43.0), (91.0, 20.0, 106.0, 29.0)],
        (0.0, 90.0),
        step=0.25,
    )
    p.pack_into_zones(
        ["R109", "R110"],
        [(102.0, 46.0, 113.0, 58.0), (88.0, 45.0, 93.0, 58.0), (71.5, 30.0, 89.5, 43.0)],
        (90.0, 0.0),
        step=0.25,
    )

    # Wake OR diodes (D64..D71) + Input caps (C35, C36, C38..C43) + Wake/IGN/Clamp passives (C44, C46, C47, C48, R97..R106)
    p.pack_into_zones(
        [f"D{64 + i}" for i in range(8)]
        + ["C35", "C36"]
        + [f"C{38 + i}" for i in range(6)]
        + ["C44", "C46", "C47", "C48"]
        + [f"R{i}" for i in range(97, 107)],
        [(29.0, 44.8, 70.0, 48.2), (50.0, 29.5, 90.0, 45.5), (10.0, 29.5, 19.0, 42.5), (5.0, 12.0, 14.0, 28.5)],
        (90.0, 0.0),
        step=0.25,
    )

    # Input 3-resistor dividers (R73..R96 = 8 channels x 3 0603 resistors)
    for ch in range(8):
        div_refs = [f"R{73 + 3 * ch}", f"R{74 + 3 * ch}", f"R{75 + 3 * ch}"]
        p.pack_into_zones(
            div_refs,
            [(49.0, 30.0, 89.5, 45.5), (10.0, 29.5, 19.0, 42.5), (85.0, 20.0, 106.0, 29.0), (5.0, 11.5, 14.5, 29.5)],
            (90.0, 0.0),
            step=0.25,
        )

    unplaced = sorted(set(infos.keys()) - set(p.placed_boxes.keys()))
    assert not unplaced, f"Unplaced footprints ({len(unplaced)}): {unplaced}"
    return p


def build_edge_cuts_outline() -> str:
    """Return canonical 126.0 x 72.0 mm rounded-corner Edge.Cuts outline (R = 2 mm)."""
    return """\t(gr_line
\t\t(start 2 0)
\t\t(end 124 0)
\t\t(stroke
\t\t\t(width 0.1)
\t\t\t(type solid)
\t\t)
\t\t(layer "Edge.Cuts")
\t\t(uuid "e0000001-0000-4000-8000-000000000001")
\t)
\t(gr_arc
\t\t(start 124 0)
\t\t(mid 125.4142 0.5858)
\t\t(end 126 2)
\t\t(stroke
\t\t\t(width 0.1)
\t\t\t(type solid)
\t\t)
\t\t(layer "Edge.Cuts")
\t\t(uuid "e0000001-0000-4000-8000-000000000002")
\t)
\t(gr_line
\t\t(start 126 2)
\t\t(end 126 70)
\t\t(stroke
\t\t\t(width 0.1)
\t\t\t(type solid)
\t\t)
\t\t(layer "Edge.Cuts")
\t\t(uuid "e0000001-0000-4000-8000-000000000003")
\t)
\t(gr_arc
\t\t(start 126 70)
\t\t(mid 125.4142 71.4142)
\t\t(end 124 72)
\t\t(stroke
\t\t\t(width 0.1)
\t\t\t(type solid)
\t\t)
\t\t(layer "Edge.Cuts")
\t\t(uuid "e0000001-0000-4000-8000-000000000004")
\t)
\t(gr_line
\t\t(start 124 72)
\t\t(end 2 72)
\t\t(stroke
\t\t\t(width 0.1)
\t\t\t(type solid)
\t\t)
\t\t(layer "Edge.Cuts")
\t\t(uuid "e0000001-0000-4000-8000-000000000005")
\t)
\t(gr_arc
\t\t(start 2 72)
\t\t(mid 0.5858 71.4142)
\t\t(end 0 70)
\t\t(stroke
\t\t\t(width 0.1)
\t\t\t(type solid)
\t\t)
\t\t(layer "Edge.Cuts")
\t\t(uuid "e0000001-0000-4000-8000-000000000006")
\t)
\t(gr_line
\t\t(start 0 70)
\t\t(end 0 2)
\t\t(stroke
\t\t\t(width 0.1)
\t\t\t(type solid)
\t\t)
\t\t(layer "Edge.Cuts")
\t\t(uuid "e0000001-0000-4000-8000-000000000007")
\t)
\t(gr_arc
\t\t(start 0 2)
\t\t(mid 0.5858 0.5858)
\t\t(end 2 0)
\t\t(stroke
\t\t\t(width 0.1)
\t\t\t(type solid)
\t\t)
\t\t(layer "Edge.Cuts")
\t\t(uuid "e0000001-0000-4000-8000-000000000008")
\t)"""


def update_footprint_block(block: str, info: FootprintInfo) -> str:
    rot_str = format_angle(info.rot)
    new_at = f"\n\t\t(at {info.x} {info.y})" if rot_str is None else f"\n\t\t(at {info.x} {info.y} {rot_str})"
    block = re.sub(r'\n\t\t\(at\s+[-\d.]+\s+[-\d.]+(?:\s+[-\d.]+)?\)', new_at, block, count=1)

    canon_pads = get_canonical_pads(info.fp)
    pad_spans = iter_sexp_blocks(block, "(pad ")
    if len(pad_spans) != len(canon_pads):
        raise RuntimeError(f"Pad count mismatch for {info.ref} ({info.fp}): pcb={len(pad_spans)} vs mod={len(canon_pads)}")

    canon_by_coord: Dict[Tuple[str, float, float], float] = {
        (num, round(px, 3), round(py, 3)): ang for num, px, py, ang in canon_pads
    }
    out_parts: List[str] = []
    cursor = 0
    for idx, (s, e, pblock) in enumerate(pad_spans):
        out_parts.append(block[cursor:s])
        pnum, px, py, _ = parse_pad_info(pblock)
        cnum, cpx, cpy, canon_ang = canon_pads[idx]
        if (pnum, round(px, 3), round(py, 3)) != (cnum, round(cpx, 3), round(cpy, 3)):
            canon_ang = canon_by_coord[(pnum, round(px, 3), round(py, 3))]
        ang_str = format_angle(canon_ang + info.rot)

        def _repl_at(m: re.Match[str]) -> str:
            return f"(at {m.group(1)} {m.group(2)})" if ang_str is None else f"(at {m.group(1)} {m.group(2)} {ang_str})"

        pblock = re.sub(r'\(at\s+([-\d.]+)\s+([-\d.]+)(?:\s+[-\d.]+)?\)', _repl_at, pblock, count=1)
        out_parts.append(pblock)
        cursor = e
    out_parts.append(block[cursor:])
    block = "".join(out_parts)

    if "(keepout" in block and info.fp == "RF_Module:ESP32-S3-WROOM-1":
        local_keepout = [(-24.0, -6.5), (24.0, -6.5), (24.0, -27.5), (-24.0, -27.5)]
        pts_world = []
        for lx, ly in local_keepout:
            rx, ry = rotate_pt(lx, ly, info.rot)
            pts_world.append(f"(xy {round(info.x + rx, 4)} {round(info.y + ry, 4)})")
        pts_str = " ".join(pts_world)
        block = re.sub(
            r'(\(polygon\s*\n\t*\(pts\s*\n?\t*)(?:\(xy\s+[-\d.]+\s+[-\d.]+\)\s*)+(\n?\t*\)\s*\n\t*\))',
            lambda m: f"{m.group(1)}{pts_str}{m.group(2)}",
            block,
            count=1,
        )

    return block


def build_zones_and_silk(nets: Dict[str, int]) -> str:
    lines: List[str] = []

    def poly_zone(net_id: int, net_name: str, layer: str, pts: List[Tuple[float, float]], priority: int = 0, min_thickness: float = 0.25, clearance: float = 0.3) -> str:
        pstr = " ".join(f"(xy {x} {y})" for x, y in pts)
        return f"""\t(zone
\t\t(net {net_id})
\t\t(net_name "{net_name}")
\t\t(layer "{layer}")
\t\t(uuid "{uid(f'zone_{layer}_{net_name}_{priority}')}")
\t\t(hatch edge 0.5)
\t\t(priority {priority})
\t\t(connect_pads
\t\t\t(clearance {clearance})
\t\t)
\t\t(min_thickness {min_thickness})
\t\t(filled_areas_thickness no)
\t\t(fill
\t\t\t(thermal_gap 0.5)
\t\t\t(thermal_bridge_width 0.5)
\t\t)
\t\t(polygon
\t\t\t(pts {pstr})
\t\t)
\t)"""

    gnd_id = nets.get("GND", 0)
    v33_id = nets.get("+3V3", 0)
    v5_id = nets.get("V_5V_SYS", 0)

    full_board = [(1.0, 1.0), (125.0, 1.0), (125.0, 71.0), (1.0, 71.0)]
    lines.append(poly_zone(gnd_id, "GND", "In1.Cu", full_board, priority=0, min_thickness=0.25, clearance=0.25))
    lines.append(poly_zone(gnd_id, "GND", "F.Cu", full_board, priority=0, min_thickness=0.25, clearance=0.25))
    lines.append(poly_zone(gnd_id, "GND", "B.Cu", full_board, priority=0, min_thickness=0.25, clearance=0.25))

    lines.append(poly_zone(v33_id, "+3V3", "In2.Cu", [(1.5, 1.5), (119.5, 1.5), (119.5, 70.5), (1.5, 70.5)], priority=1, min_thickness=0.25, clearance=0.25))
    lines.append(poly_zone(v5_id, "V_5V_SYS", "In2.Cu", [(30.0, 37.5), (46.5, 37.5), (46.5, 47.0), (30.0, 47.0)], priority=2, min_thickness=0.35, clearance=0.3))

    return "\n".join(lines)


def main() -> None:
    txt = PCB_PATH.read_text(encoding="utf-8")

    # Strip all top-level zones and board drawings on Edge.Cuts, F.SilkS, B.SilkS, B.Mask BEFORE splitting footprints
    for prefix in ("\n\t(zone", "\n\t(gr_line", "\n\t(gr_arc", "\n\t(gr_poly", "\n\t(gr_text"):
        for s, e, b in reversed(iter_sexp_blocks(txt, prefix)):
            if prefix == "\n\t(zone" or any(
                f'(layer "{lyr}")' in b for lyr in ("Edge.Cuts", "F.SilkS", "B.SilkS", "B.Mask")
            ):
                txt = txt[:s] + txt[e:]

    nets = {name: int(num) for num, name in re.findall(r'^\t\(net (\d+) "([^"]*)"\)', txt, re.M)}

    parts = re.split(r'(?=\n\t\(footprint )', txt)
    header = parts[0]
    fp_blocks = parts[1:]
    tail = ""
    if fp_blocks:
        m_tail = re.search(r'(\n\t\(embedded_fonts.*\Z|\n\)\Z)', fp_blocks[-1], re.S)
        if m_tail:
            tail = m_tail.group(1)
            fp_blocks[-1] = fp_blocks[-1][:m_tail.start()]

    infos: Dict[str, FootprintInfo] = {}
    ordered_refs: List[str] = []
    for idx, b in enumerate(fp_blocks):
        fp = re.search(r'\(footprint "([^"]+)"', b).group(1)
        ref = re.search(r'\(property "Reference" "([^"]+)"', b).group(1)
        val = re.search(r'\(property "Value" "([^"]+)"', b).group(1)
        infos[ref] = FootprintInfo(idx, ref, val, fp, b)
        ordered_refs.append(ref)

    placer = build_floorplan(infos)
    new_blocks = [update_footprint_block(infos[ref].block, infos[ref]) for ref in ordered_refs]
    zones_silk = build_zones_and_silk(nets)
    edge_cuts = build_edge_cuts_outline()

    out_txt = header + "".join(new_blocks) + "\n" + edge_cuts + "\n" + zones_silk + tail
    PCB_PATH.write_text(out_txt, encoding="utf-8")
    print(f"Successfully placed {len(placer.placed_boxes)} footprints on {BOARD_W}x{BOARD_H}mm and added 4-layer copper zones to {PCB_PATH}")


if __name__ == "__main__":
    main()
