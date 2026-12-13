#!/usr/bin/env python3
"""Zone-aware automated PCB floorplanner, placer, and 4-layer copper zone generator for SwitchBot v1.0 Rev B."""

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


BOARD_W = 100.0
BOARD_H = 100.0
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
                for obox in oboxes:
                    if rects_overlap(box, obox):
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
    # PHASE A: Place ALL anchor components (100.0 x 100.0 mm Rev B Envelope)
    # ==========================================================================
    # 0. Corner M3 mounting holes (Hammond 1554H2GYCL direct PCB standoffs)
    for href, hx, hy in [("H1", 4.5, 4.5), ("H2", 95.5, 4.5), ("H3", 4.5, 95.5), ("H4", 95.5, 95.5)]:
        p.place_exact(href, hx, hy, 0.0)

    # 1. Top-Left 100A Battery M6 Studs + SMDJ24CA Load-Dump TVS + Shared PROFET Ground Rev-Pol
    p.place_exact("J1", 14.6, 11.0, 0.0)
    p.place_exact("J2", 14.6, 24.8, 0.0)
    p.place_exact("D1", 24.8, 10.8, 90.0)
    p.place_exact("D38", 24.8, 24.0, 90.0)
    p.place_exact("R54", 24.8, 30.4, 0.0)

    # 2. Top Edge Single-Wire +12V Output Terminals:
    #    J3 (6-pos 5.08mm CH1..CH6 L-to-R) & J4 (2-pos 7.62mm CH7..CH8 L-to-R)
    p.place_exact("J3", 57.6, 7.0, 180.0)   # pads 6..1 at x = 32.20 .. 57.60
    p.place_exact("J4", 84.5, 6.55, 180.0)  # pads 2..1 at x = 76.88, 84.50

    # 3. Right RF Zone: U1 (ESP32-S3-WROOM-1-N8, rot=270, antenna flush at x=100)
    p.place_exact("U1", 85.0, 60.5, 270.0, allow_edge_crtyd=True)

    # 4. Top PROFET Array:
    #    CH1..CH6: U6..U11 (rot=90, OUT pins facing UP toward J3; IN/DEN/IS/GND facing DOWN)
    #    CH7..CH8: U12..U13 (rot=270, OUT pins facing UP toward J4)
    ch16_xs = [round(31.6 + i * 6.50, 2) for i in range(6)]  # 31.60 .. 64.10
    for idx, cx in enumerate(ch16_xs):
        p.place_exact(f"U{6 + idx}", cx, 22.0, 90.0)
        p.place_exact(f"LED{35 + idx}", round(cx - 0.85, 2), 16.0, 90.0)
        p.place_exact(f"LED{43 + idx}", round(cx + 1.45, 2), 16.0, 90.0)

    p.place_exact("U12", 73.8, 28.4, 270.0)
    p.place_exact("U13", 85.5, 28.4, 270.0)
    p.place_exact("LED41", 75.73, 16.1, 90.0)  # FLT_7_RED (centered under J4.2 = 76.88)
    p.place_exact("LED49", 78.03, 16.1, 90.0)  # OUT7_ON_GRN
    p.place_exact("LED42", 83.35, 16.1, 90.0)  # FLT_8_RED (centered under J4.1 = 84.50)
    p.place_exact("LED50", 85.65, 16.1, 90.0)  # OUT8_ON_GRN
    p.place_exact("RT1", 94.0, 17.0, 90.0)     # Board thermistor in PROFET thermal bay

    # 5. Left Edge: USB-C (J16) & Consolidated Dual 5V Addr RGB Terminal (J13)
    p.place_exact("J16", 3.8, 40.5, 270.0, allow_edge_crtyd=True)
    p.place_exact("R6", 11.8, 39.2, 0.0)
    p.place_exact("R7", 11.8, 41.4, 0.0)
    p.place_exact("D14", 12.0, 44.6, 0.0)
    p.place_exact("D37", 13.0, 48.6, 0.0)

    # J13 (6-pos 3.81mm Dual 5V Addr RGB) on Left Edge below J16 (wire entry facing LEFT)
    p.place_exact("J13", 4.6, 54.0, 270.0, allow_edge_crtyd=True)  # x=[0.27..8.80], y=[51.60..75.46]
    # 5V Addr RGB conditioning adjacent to J13
    p.place_exact("F2", 12.8, 53.2, 0.0)
    p.place_exact("Q5", 12.0, 57.4, 0.0)
    p.place_exact("R118", 12.0, 60.4, 0.0)
    p.place_exact("C60", 16.4, 56.8, 0.0)
    p.place_exact("C61", 16.4, 59.4, 0.0)
    p.place_exact("U19", 12.2, 63.4, 0.0)
    p.place_exact("R119", 16.4, 63.4, 0.0)
    p.place_exact("U20", 12.2, 67.6, 0.0)
    p.place_exact("R120", 16.4, 67.6, 0.0)
    p.place_exact("D12", 12.4, 72.2, 0.0)

    # 6. Collapsed 2-IC Power Tree (U2 LMR36520 5.17V -> Q6/Q7 V_5V_AUX & D36/D37 OR -> U3 SY8089 +3V3)
    p.place_exact("F1", 15.0, 34.8, 0.0)
    p.place_exact("D31", 23.8, 35.6, 180.0)
    p.place_exact("C1", 23.2, 43.8, 0.0)
    p.place_exact("C2", 31.8, 40.4, 0.0)
    p.place_exact("C4", 36.8, 40.4, 0.0)
    p.place_exact("C3", 40.4, 40.2, 90.0)
    p.place_exact("C5", 42.4, 40.2, 90.0)
    p.place_exact("R3", 30.2, 44.8, 90.0)
    p.place_exact("U2", 36.2, 45.0, 0.0)
    p.place_exact("C6", 41.8, 44.2, 90.0)
    p.place_exact("C7", 41.8, 47.8, 90.0)
    p.place_exact("R1", 34.2, 49.4, 0.0)
    p.place_exact("R2", 37.8, 49.4, 0.0)
    p.place_exact("L1", 23.0, 53.2, 0.0)
    p.place_exact("C8", 29.0, 51.6, 0.0)
    p.place_exact("C9", 29.0, 54.2, 0.0)
    p.place_exact("C58", 29.0, 56.8, 0.0)

    # Switched V_5V_AUX (Q6/Q7/R31) & V_5V_SYS + VBUS OR-ing (D36)
    p.place_exact("Q7", 21.6, 59.4, 0.0)
    p.place_exact("Q6", 21.6, 63.4, 0.0)
    p.place_exact("R31", 25.6, 65.6, 0.0)
    p.place_exact("D36", 34.8, 53.2, 0.0)
    p.place_exact("C11", 26.8, 62.2, 90.0)

    # U3 (SY8089AAAC 3.33V) + L2 + Output Caps
    p.place_exact("C12", 29.6, 61.0, 90.0)
    p.place_exact("U3", 34.0, 61.0, 0.0)
    p.place_exact("R4", 32.4, 65.0, 0.0)
    p.place_exact("R5", 36.0, 65.0, 0.0)
    p.place_exact("L2", 39.8, 61.0, 0.0)
    p.place_exact("C13", 39.8, 65.0, 0.0)
    p.place_exact("C14", 29.6, 64.8, 90.0)

    # VBATT_SENSE & TEMP_SENSE dividers
    p.place_exact("R8", 34.2, 56.4, 0.0)
    p.place_exact("R9", 37.8, 56.4, 0.0)
    p.place_exact("C22", 40.4, 56.4, 90.0)
    p.place_exact("D16", 44.6, 51.4, 0.0)
    p.place_exact("R10", 44.6, 39.6, 90.0)
    p.place_exact("C23", 44.6, 47.6, 0.0)

    # 7. Bottom Edge Signal & 12V RGBW Connectors: J11 (Inputs+IGN), J12 (CAN-IHS), J15 (12V RGBW)
    p.place_exact("J11", 12.2, 93.2, 0.0)   # x=[9.80..48.89], y=[89.00..97.53]
    p.place_exact("J12", 52.8, 93.2, 0.0)   # x=[50.40..62.82], y=[89.00..97.53]
    p.place_exact("J15", 68.0, 92.2, 0.0)   # x=[64.96..91.36], y=[86.49..97.53]

    # 7a. Universal Inputs Protection & Conditioning above J11 (x=10..49, y=69..90)
    tvs_xs = [11.8 + i * 4.25 for i in range(9)]  # 11.80 .. 45.80
    for idx, tx in enumerate(tvs_xs):
        p.place_exact(f"D{3 + idx}", tx, 84.9, 90.0)
    for idx in range(9):
        ref = f"D{56 + idx}" if idx < 8 else "D72"
        rx = 11.6 + idx * 4.30
        ry = 76.4 if (idx % 2 == 0) else 79.0
        p.place_exact(ref, rx, ry, 0.0)
    # 8 1N4148WS wake-OR diodes (D64..D71) + input filter caps C47..C54 + C57 (IGN)
    for idx in range(8):
        p.place_exact(f"D{64 + idx}", 19.6 + idx * 3.1, 72.6, 90.0)
        p.place_exact(f"C{47 + idx}", 19.6 + idx * 3.1, 68.8, 90.0)
    p.place_exact("C57", 45.4, 72.6, 90.0)
    p.place_exact("R114", 44.0, 68.8, 0.0)
    p.place_exact("R115", 47.4, 68.8, 0.0)

    # 7b. CAN-IHS above J12 (x=50..63, y=71..89)
    p.place_exact("D15", 52.8, 85.2, 0.0)
    p.place_exact("L3", 58.6, 85.2, 0.0)
    p.place_exact("R116", 51.8, 82.2, 0.0)
    p.place_exact("R117", 55.4, 82.2, 0.0)
    p.place_exact("U14", 53.6, 77.2, 0.0)
    p.place_exact("JP1", 60.8, 77.5, 0.0)
    p.place_exact("C59", 54.6, 72.8, 0.0)

    # 7c. 12V RGBW Solid-State Power Stage above J15 (x=63..91, y=71..86)
    for idx, (qref, r_ser, r_pd) in enumerate([
        ("Q1", "R124", "R126"),
        ("Q2", "R127", "R128"),
        ("Q3", "R129", "R130"),
        ("Q4", "R131", "R132"),
    ]):
        qx = round(73.1 + idx * 5.05, 2)
        p.place_exact(qref, qx, 82.5, 0.0)
        p.place_exact(r_ser, qx, 79.5, 0.0)
        p.place_exact(r_pd, qx, 77.5, 0.0)
    p.place_exact("U21", 67.2, 80.5, 270.0)
    p.place_exact("R121", 65.2, 75.3, 0.0)
    p.place_exact("R122", 68.6, 75.3, 0.0)
    p.place_exact("R123", 65.2, 73.3, 0.0)
    p.place_exact("C62", 68.6, 73.3, 0.0)
    p.place_exact("D73", 73.2, 74.7, 0.0)

    # 8. MCU & LOGIC CORE (x=42..91, y=35..74)
    status_pairs = [
        ("LED29", "R11"),
        ("LED31", "R38"),
        ("LED32", "R39"),
        ("LED33", "R40"),
        ("LED34", "R41"),
    ]
    for idx, (lref, rref) in enumerate(status_pairs):
        lx = 69.0 + idx * 4.4
        p.place_exact(lref, lx, 43.4, 0.0)
        p.place_exact(rref, lx, 45.6, 0.0)

    # 8b. ESP32-S3-WROOM-1-N8 bypass caps right beside U1.2 (U1 at 85.0, 60.5, rot=270 -> pad 2 at x=88.99, y=51.75)
    p.place_exact("C31", 76.2, 47.8, 0.0)
    p.place_exact("C32", 79.8, 47.8, 0.0)
    p.place_exact("C33", 83.4, 47.8, 0.0)

    # 8c. RESET (SW2) & BOOT (SW1) switches + pullups/EN cap
    p.place_exact("SW2", 67.2, 54.2, 0.0)
    p.place_exact("SW1", 67.2, 62.8, 0.0)
    p.place_exact("R32", 65.4, 71.0, 0.0)
    p.place_exact("C34", 69.0, 71.0, 0.0)
    p.place_exact("R33", 65.4, 67.0, 0.0)
    p.place_exact("R34", 69.0, 67.0, 0.0)
    p.place_exact("R35", 65.4, 69.0, 0.0)
    p.place_exact("R36", 69.0, 69.0, 0.0)
    p.place_exact("R37", 77.8, 72.6, 0.0)

    # 8d. Shift Registers (U17 FLT LEDs, U18 SYS/CTRL), Analog Muxes (U15 Inputs, U16 IS), & Wake Comparator (U25)
    p.place_exact("U16", 50.8, 43.4, 0.0)    # IS mux right below CH1..CH6
    p.place_exact("C38", 45.2, 44.0, 90.0)
    p.place_exact("U17", 59.4, 43.4, 0.0)    # FLT LED 74HC595
    p.place_exact("C35", 65.0, 44.0, 90.0)
    for i in range(8):
        p.place_exact(f"R{46 + i}", round(48.0 + i * 1.9, 2), 50.5, 90.0)

    p.place_exact("U18", 59.0, 60.0, 0.0)    # SYS/CTRL 74HC595
    p.place_exact("C36", 59.0, 66.4, 0.0)
    p.place_exact("R42", 52.8, 54.8, 0.0)
    p.place_exact("R43", 52.8, 56.8, 0.0)
    p.place_exact("R44", 52.8, 58.8, 0.0)
    p.place_exact("R45", 52.8, 60.8, 0.0)
    p.place_exact("R125", 52.8, 62.8, 0.0)

    p.place_exact("U15", 46.8, 60.0, 0.0)    # Input MUX
    p.place_exact("C37", 48.6, 53.2, 0.0)

    # Wake Comparator U25 (MCP6541T-I/OT) + 1M/470k/100k/10nF/C56
    p.place_exact("U25", 59.4, 70.0, 0.0)
    p.place_exact("R111", 52.6, 65.6, 0.0)
    p.place_exact("R112", 52.6, 67.6, 0.0)
    p.place_exact("R113", 52.6, 69.6, 0.0)
    p.place_exact("C55", 55.8, 70.0, 90.0)
    p.place_exact("C56", 59.4, 73.2, 0.0)

    # ==========================================================================
    # PHASE B: Auto-pack PROFET CH1..8 passives & Input 3-resistor dividers
    # ==========================================================================
    # Deterministic, ruler-straight identical passive grids under U6..U11 (CH1..CH6) and U12..U13 (CH7..CH8)
    for ch in range(1, 7):
        cx = ch16_xs[ch - 1]
        base_r = 55 + (ch - 1) * 4
        # Row 1: BAV99 clamp (SOT-23) + 1N4148WS diode (SOD-323)
        p.place_exact(f"D{18 + ch}", round(cx - 1.15, 2), 28.10, 90.0)
        p.place_exact(f"D{47 + ch}", round(cx + 1.90, 2), 28.10, 90.0)
        # Row 2: 3x 0603 resistors evenly aligned across channel pitch (clears D31 on CH1)
        p.place_exact(f"R{base_r + 1}", round(cx - 1.75, 2), 31.95, 90.0)
        p.place_exact(f"R{base_r + 2}", round(cx + 0.10, 2), 31.95, 90.0)
        p.place_exact(f"R{base_r}", round(cx + 1.95, 2), 31.95, 90.0)
        # Row 3: IS filter cap + ON LED resistor aligned directly with Row 2 outer columns
        p.place_exact(f"C{38 + ch}", round(cx - 1.75, 2), 35.40, 90.0)
        p.place_exact(f"R{base_r + 3}", round(cx + 1.95, 2), 35.40, 90.0)

    for ch, ux in ((7, 73.8), (8, 85.5)):
        base_r = 55 + (ch - 1) * 4
        # Col 1: BAV99 clamp (SOT-23, vertical)
        p.place_exact(f"D{18 + ch}", round(ux - 3.60, 2), 37.55, 90.0)
        # Col 2: 1N4148WS + R_in + C_is stacked cleanly
        p.place_exact(f"D{47 + ch}", round(ux + 0.15, 2), 36.20, 0.0)
        p.place_exact(f"R{base_r}", round(ux + 0.15, 2), 38.25, 0.0)
        p.place_exact(f"C{38 + ch}", round(ux + 0.15, 2), 40.08, 0.0)
        # Col 3: 3x 0603 resistors stacked cleanly (clears U1 antenna keepout on CH8)
        p.place_exact(f"R{base_r + 3}", round(ux + 3.70, 2), 35.95, 0.0)
        p.place_exact(f"R{base_r + 2}", round(ux + 3.70, 2), 37.78, 0.0)
        p.place_exact(f"R{base_r + 1}", round(ux + 3.70, 2), 39.61, 0.0)

    # Universal Input dividers (R87..R110 = 8 channels x 3 0603 resistors)
    for ch in range(8):
        div_refs = [f"R{87 + 3 * ch}", f"R{88 + 3 * ch}", f"R{89 + 3 * ch}"]
        p.pack_into_zones(
            div_refs,
            [(18.5, 65.0, 48.5, 77.5), (1.5, 76.0, 9.8, 86.2), (10.5, 70.0, 49.0, 82.5)],
            (90.0, 0.0),
            step=0.25,
        )

    unplaced = sorted(set(infos.keys()) - set(p.placed_boxes.keys()))
    assert not unplaced, f"Unplaced footprints ({len(unplaced)}): {unplaced}"
    return p


def build_edge_cuts_outline() -> str:
    """Return canonical 100.0 x 100.0 mm rounded-corner Edge.Cuts outline (R = 3 mm)."""
    return """\t(gr_line
\t\t(start 3 0)
\t\t(end 97 0)
\t\t(stroke
\t\t\t(width 0.1)
\t\t\t(type solid)
\t\t)
\t\t(layer "Edge.Cuts")
\t\t(uuid "e0000001-0000-4000-8000-000000000001")
\t)
\t(gr_arc
\t\t(start 97 0)
\t\t(mid 99.1213 0.8787)
\t\t(end 100 3)
\t\t(stroke
\t\t\t(width 0.1)
\t\t\t(type solid)
\t\t)
\t\t(layer "Edge.Cuts")
\t\t(uuid "e0000001-0000-4000-8000-000000000002")
\t)
\t(gr_line
\t\t(start 100 3)
\t\t(end 100 97)
\t\t(stroke
\t\t\t(width 0.1)
\t\t\t(type solid)
\t\t)
\t\t(layer "Edge.Cuts")
\t\t(uuid "e0000001-0000-4000-8000-000000000003")
\t)
\t(gr_arc
\t\t(start 100 97)
\t\t(mid 99.1213 99.1213)
\t\t(end 97 100)
\t\t(stroke
\t\t\t(width 0.1)
\t\t\t(type solid)
\t\t)
\t\t(layer "Edge.Cuts")
\t\t(uuid "e0000001-0000-4000-8000-000000000004")
\t)
\t(gr_line
\t\t(start 97 100)
\t\t(end 3 100)
\t\t(stroke
\t\t\t(width 0.1)
\t\t\t(type solid)
\t\t)
\t\t(layer "Edge.Cuts")
\t\t(uuid "e0000001-0000-4000-8000-000000000005")
\t)
\t(gr_arc
\t\t(start 3 100)
\t\t(mid 0.8787 99.1213)
\t\t(end 0 97)
\t\t(stroke
\t\t\t(width 0.1)
\t\t\t(type solid)
\t\t)
\t\t(layer "Edge.Cuts")
\t\t(uuid "e0000001-0000-4000-8000-000000000006")
\t)
\t(gr_line
\t\t(start 0 97)
\t\t(end 0 3)
\t\t(stroke
\t\t\t(width 0.1)
\t\t\t(type solid)
\t\t)
\t\t(layer "Edge.Cuts")
\t\t(uuid "e0000001-0000-4000-8000-000000000007")
\t)
\t(gr_arc
\t\t(start 0 3)
\t\t(mid 0.8787 0.8787)
\t\t(end 3 0)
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

    gnd_id = nets["GND"]
    v12_id = nets["+12V"]
    v33_id = nets["+3V3"]

    full_board = [(1.0, 1.0), (99.0, 1.0), (99.0, 99.0), (1.0, 99.0)]
    lines.append(poly_zone(gnd_id, "GND", "In1.Cu", full_board, priority=0, min_thickness=0.25, clearance=0.25))
    lines.append(poly_zone(gnd_id, "GND", "F.Cu", full_board, priority=0, min_thickness=0.25, clearance=0.25))
    lines.append(poly_zone(gnd_id, "GND", "B.Cu", full_board, priority=0, min_thickness=0.25, clearance=0.25))

    lines.append(poly_zone(v12_id, "+12V", "In2.Cu", [(2.0, 2.0), (98.0, 2.0), (98.0, 34.0), (2.0, 34.0)], priority=1, min_thickness=0.4, clearance=0.35))
    lines.append(poly_zone(v33_id, "+3V3", "In2.Cu", [(12.0, 35.0), (90.5, 35.0), (90.5, 86.0), (12.0, 86.0)], priority=1, min_thickness=0.25, clearance=0.25))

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
