#!/usr/bin/env python3
"""Zone-aware automated PCB floorplanner, placer, and 4-layer copper zone generator for SwitchBot v1.0 Rev A."""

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

BOARD_W = 150.0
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
        # fallback to pads with 0.3mm margin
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
            # T-shaped courtyard: main shielded body + right-edge PCB antenna keepout wing
            return [
                (x - 13.47, y - 9.77, x + 6.78, y + 9.78),
                (x + 6.72, y - 24.02, x + 27.78, y + 24.03),
            ]
        return [bbox_at(self.infos[ref].crtyd_pts, x, y, rot)]

    def collides(self, ref: str, boxes: List[Tuple[float, float, float, float]], allow_rf_margin: bool = False) -> Optional[str]:
        if not allow_rf_margin:
            # Check pad clearance to board edges (>= 1.0mm)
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
            # Verify pad edges explicitly even when allow_edge_crtyd is True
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
    # PHASE A: Place ALL anchor components first (zero overlap with later anchors)
    # ==========================================================================
    # 0. M3 mounting holes
    for href, hx, hy in [("H1", 5.0, 5.0), ("H2", 145.0, 5.0), ("H3", 5.0, 95.0), ("H4", 145.0, 95.0)]:
        p.place_exact(href, hx, hy, 0.0)

    # 1. Top-Left Main 100A Battery M6 Studs + Load Dump TVS D1
    p.place_exact("J1", 15.2, 13.5, 0.0)
    p.place_exact("J2", 15.2, 31.5, 0.0)
    p.place_exact("D1", 26.5, 16.5, 90.0)

    # 2. Top Edge: Output Terminals (J3..J8 MKDS-3 @ 12mm pitch, J9..J10 MKDS-5 30A @ 17mm pitch)
    j_xs = [41.5 + i * 12.0 for i in range(6)] + [117.5, 134.5]
    for idx, jx in enumerate(j_xs):
        p.place_exact(f"J{3 + idx}", jx, 7.8, 180.0)

    out_led_res = ["R54", "R58", "R62", "R66", "R70", "R74", "R78", "R82"]
    for idx, jx in enumerate(j_xs):
        if idx < 6:
            cx = jx - 2.54
            p.place_exact(f"LED{51 + idx}", cx - 2.5, 15.6, 0.0)
            p.place_exact(f"LED{31 + idx}", cx + 1.3, 15.6, 0.0)
            p.place_exact(out_led_res[idx], cx, 18.2, 0.0)
        elif idx == 6:
            cx = jx - 3.81
            p.place_exact(f"LED{51 + idx}", cx - 2.2, 16.8, 0.0)
            p.place_exact(f"LED{31 + idx}", cx + 2.2, 16.8, 0.0)
            p.place_exact(out_led_res[idx], 111.5, 37.2, 90.0)
        else:
            cx = jx - 3.81
            p.place_exact(f"LED{51 + idx}", cx - 2.2, 16.8, 0.0)
            p.place_exact(f"LED{31 + idx}", cx + 2.2, 16.8, 0.0)
            p.place_exact(out_led_res[idx], 128.5, 37.2, 90.0)

    # 3. Right RF Zone: U1 (ESP32-S3-WROOM-1, rot=270, antenna at RIGHT edge x=150) — inside MCU & LOGIC CORE
    p.place_exact("U1", 135.0, 58.5, 270.0, allow_edge_crtyd=True)

    # 4. Compressed PROFET Power Band (CH1..CH6 @ y=22.8, CH7..CH8 @ y=28.5)
    for idx in range(6):
        cx = j_xs[idx] - 2.54
        p.place_exact(f"U{6 + idx}", cx, 22.8, 0.0)
    p.place_exact("U12", 115.0, 28.5, 270.0)
    p.place_exact("U13", 132.0, 28.5, 270.0)
    p.place_exact("RT1", 107.2, 30.8, 0.0)
    p.place_exact("R50", 27.5, 25.0, 180.0)
    p.place_exact("D38", 27.5, 31.3, 0.0)

    # 5. Left Edge USB-C (J16) & Power Block (Prot -> CAN LDO -> Buck1 -> USB-C + LM66200 ORing -> Buck2)
    # 5a. 12V Input Protection & Bulk Filter
    p.place_exact("F1", 7.5, 42.8, 0.0)
    p.place_exact("D31", 18.8, 43.0, 180.0)
    p.place_exact("D2", 28.5, 42.6, 0.0)
    p.place_exact("C1", 7.8, 51.4, 0.0)

    # 5b. CAN 5V LDO (U4) + VBATT_SENSE / TEMP_SENSE
    p.place_exact("C18", 35.4, 42.2, 0.0)
    p.place_exact("U4", 39.4, 42.2, 180.0)
    p.place_exact("C19", 43.2, 42.2, 0.0)
    p.place_exact("D16", 48.0, 41.6, 0.0)
    p.place_exact("R8", 35.4, 45.2, 0.0)
    p.place_exact("R9", 39.4, 45.2, 0.0)
    p.place_exact("C22", 43.4, 45.2, 0.0)
    p.place_exact("R10", 48.0, 44.6, 0.0)
    p.place_exact("C23", 48.0, 46.6, 0.0)

    # 5c. Buck #1: U2 (LMR36520 12V->3.3V) + L1
    p.place_exact("C2", 16.0, 48.2, 0.0)
    p.place_exact("C4", 16.0, 51.0, 0.0)
    p.place_exact("C3", 16.0, 53.4, 0.0)
    p.place_exact("C5", 20.2, 48.2, 90.0)
    p.place_exact("R3", 20.2, 51.8, 90.0)
    p.place_exact("U2", 25.6, 50.4, 0.0)
    p.place_exact("C6", 31.2, 49.6, 90.0)
    p.place_exact("C7", 31.2, 53.2, 90.0)
    p.place_exact("R1", 24.0, 54.6, 0.0)
    p.place_exact("R2", 27.6, 54.6, 0.0)
    p.place_exact("L1", 36.2, 50.4, 0.0)
    p.place_exact("C8", 41.2, 50.4, 90.0)
    p.place_exact("C9", 43.6, 50.4, 90.0)
    p.place_exact("C10", 46.8, 50.4, 90.0)

    # 5d. USB-C (J16 flush at left PCB edge) + ESD (D14) + USB 3.3V LDO (U5) + U26 LM66200 dual ideal diode
    p.place_exact("J16", 6.1, 59.0, 270.0, allow_edge_crtyd=True)
    p.place_exact("C20", 13.2, 57.4, 0.0)
    p.place_exact("R6", 13.2, 60.0, 0.0)
    p.place_exact("R7", 13.2, 62.0, 0.0)
    p.place_exact("D14", 13.4, 65.2, 0.0)
    p.place_exact("U5", 17.6, 57.4, 0.0)
    p.place_exact("C21", 17.6, 60.4, 0.0)
    p.place_exact("U26", 17.6, 63.6, 0.0)

    # 5e. Buck #2: U3 (LMR36520 12V->5V Aux) + L2 + Output Caps
    p.place_exact("C11", 22.6, 59.2, 90.0)
    p.place_exact("C12", 25.0, 59.6, 90.0)
    p.place_exact("U3", 30.5, 60.4, 0.0)
    p.place_exact("C13", 36.0, 59.6, 90.0)
    p.place_exact("C14", 36.0, 63.2, 90.0)
    p.place_exact("R4", 28.5, 64.6, 0.0)
    p.place_exact("R5", 32.2, 64.6, 0.0)
    p.place_exact("L2", 40.8, 60.6, 0.0)
    p.place_exact("C15", 47.2, 59.2, 0.0)
    p.place_exact("C16", 47.2, 61.8, 0.0)
    p.place_exact("C17", 47.2, 64.2, 0.0)

    # 6. Bottom Edge Signal Connectors & Conditioning ICs
    p.place_exact("J11", 15.0, 93.0, 0.0)
    p.place_exact("J12", 56.2, 93.0, 0.0)
    p.place_exact("J13", 70.8, 93.0, 0.0)
    p.place_exact("J14", 84.0, 93.0, 0.0)
    p.place_exact("J15", 116.8, 92.2, 0.0)

    # Analog 12V RGBW power stage (rectangular bay x=95.4..141.0, y=70.8..99.45):
    # Top row D32..D35 horizontal, middle-right R115/117/119/121 above Q1..Q4 above J15,
    # bottom-left F3 horizontal beside J15.1 under U21..U24 (rot=0) + passives.
    p.place_exact("F3", 99.8, 92.35, 0.0)
    for ch_idx, (dref, dx, r_ser, r_pd, qref, qx, cref, r_dec, u_x) in enumerate([
        ("D32", 101.6, "R115", "R116", "Q1", 113.0, "C56", "R126", 97.90),
        ("D33", 112.8, "R117", "R118", "Q2", 120.8, "C57", "R127", 102.38),
        ("D34", 124.0, "R119", "R120", "Q3", 128.6, "C58", "R128", 106.86),
        ("D35", 135.2, "R121", "R122", "Q4", 136.4, "C59", "R129", 111.34),
    ]):
        col_x = round(97.50 + ch_idx * 3.32, 2)
        p.place_exact(dref, dx, 74.7, 0.0)
        p.place_exact(r_ser, round(qx - 1.8, 2), 79.35, 0.0)
        p.place_exact(qref, qx, 83.4, 0.0)
        p.place_exact(cref, col_x, 79.35, 0.0)
        p.place_exact(r_dec, col_x, 81.20, 0.0)
        p.place_exact(r_pd, col_x, 83.05, 0.0)
        p.place_exact(f"U{21 + ch_idx}", u_x, 88.35, 0.0)

    # CAN-IHS (top-to-bottom U14 -> L3 horizontal -> D15/J12, switchable termination beside JP1)
    p.place_exact("C51", 56.0, 71.8, 0.0)
    p.place_exact("C52", 59.8, 71.8, 0.0)
    p.place_exact("U14", 57.8, 76.2, 0.0)
    p.place_exact("JP1", 64.2, 74.2, 0.0)
    p.place_exact("R111", 64.2, 79.8, 0.0)
    p.place_exact("R110", 64.2, 81.8, 0.0)
    p.place_exact("L3", 57.4, 83.4, 0.0)
    p.place_exact("D15", 64.0, 85.4, 0.0)

    # 5V ADDR RGB (two parallel vertical lanes RGB1->J13, RGB2->J14; Q5/R112 on right)
    p.place_exact("C54", 73.8, 72.2, 0.0)
    p.place_exact("U19", 73.8, 75.8, 0.0)
    p.place_exact("R113", 74.6, 79.4, 0.0)
    p.place_exact("F2", 71.5, 84.8, 0.0)
    p.place_exact("D12", 77.2, 84.8, 0.0)

    p.place_exact("C55", 82.0, 72.2, 0.0)
    p.place_exact("U20", 82.0, 75.8, 0.0)
    p.place_exact("R114", 82.0, 79.4, 0.0)
    p.place_exact("D13", 87.8, 84.8, 0.0)

    p.place_exact("Q5", 89.2, 74.0, 0.0)
    p.place_exact("R112", 89.2, 77.2, 0.0)

    # Dedicated 9-Column Universal Input Bank (aligned above J11 pins 1..9)
    col_xs = [13.5 + i * 4.25 for i in range(9)]  # 13.50 .. 47.50
    for idx, col_x in enumerate(col_xs):
        p.place_exact(f"D{3 + idx}", col_x, 72.6, 90.0)     # D3..D11 vertical SMAJ24CA
        p.place_exact(f"D{39 + idx}", col_x, 79.2, 0.0)     # D39..D47 BAT54S
        p.place_exact(f"C{42 + idx}", col_x, 83.0, 0.0)     # C42..C50 input filter caps
        if idx < 8:
            p.place_exact(f"LED{39 + idx}", col_x, 85.9, 0.0)  # LED39..LED46 amber LEDs

    # Left Vertical Column (x = 6.2): 4x BAT54A Wake-OR Diodes
    for idx in range(4):
        p.place_exact(f"D{27 + idx}", 6.2, 73.0 + idx * 4.2, 0.0)

    # 7. Unified MCU & LOGIC CORE (Signal-Flow Sub-Clusters: Muxes -> Expanders -> Controls -> U1)
    # 7a. Current-Sense Mux U16 (upper-left, directly below CH1..CH6 PROFETs)
    p.place_exact("U16", 59.5, 47.4, 90.0)
    p.place_exact("C31", 68.5, 44.1, 0.0)
    p.place_exact("D18", 68.5, 47.4, 0.0)

    # 7b. Universal Input Dividers (R83..R106) + Input Mux U15 + LM393 Wake Comparator U25
    for ch in range(8):
        row_y = round(52.8 + ch * 1.92, 2)
        p.place_exact(f"R{83 + 3 * ch}", 55.2, row_y, 0.0)
        p.place_exact(f"R{84 + 3 * ch}", 58.7, row_y, 0.0)
        p.place_exact(f"R{85 + 3 * ch}", 62.2, row_y, 0.0)
    p.place_exact("U15", 68.5, 59.6, 0.0)
    p.place_exact("C30", 68.5, 52.6, 0.0)
    p.place_exact("D17", 74.8, 54.4, 90.0)
    p.place_exact("R107", 67.0, 66.6, 0.0)
    p.place_exact("R108", 70.8, 66.6, 0.0)
    p.place_exact("R109", 74.6, 66.6, 0.0)
    p.place_exact("U25", 85.0, 64.5, 0.0)
    p.place_exact("C60", 78.6, 62.7, 0.0)
    p.place_exact("R130", 78.6, 64.7, 0.0)
    p.place_exact("R131", 78.6, 66.7, 0.0)
    p.place_exact("R132", 91.4, 62.7, 0.0)
    p.place_exact("R133", 91.4, 64.7, 0.0)
    p.place_exact("R123", 91.4, 66.7, 0.0)

    # 7c. LED Expander U17 + North/South 8-Resistor Banks
    p.place_exact("U17", 83.8, 52.2, 270.0)
    for i in range(8):
        p.place_exact(f"R{27 + i}", round(77.0 + i * 1.95, 2), 45.4, 90.0)
        p.place_exact(f"R{35 + i}", round(77.0 + i * 1.95, 2), 59.0, 90.0)
    p.place_exact("C32", 90.4, 52.2, 90.0)

    # 7d. System Status LEDs + Paired Resistors + Control Expander U18
    for idx, (lref, rref) in enumerate([
        ("LED29", "R11"), ("LED47", "R46"), ("LED48", "R47"), ("LED49", "R48"), ("LED50", "R49")
    ]):
        lx = 95.5 + idx * 5.0
        p.place_exact(lref, lx, 45.8, 0.0)
        p.place_exact(rref, lx, 48.2, 0.0)
    p.place_exact("U18", 97.5, 55.4, 0.0)
    p.place_exact("C33", 94.4, 62.6, 90.0)
    p.place_exact("R43", 98.0, 61.6, 0.0)
    p.place_exact("R44", 98.0, 63.6, 0.0)
    p.place_exact("R45", 98.0, 65.6, 0.0)

    # 7e. Controls (RESET / BOOT) & U1 Pin-Edge Support Passives + C26..C28 right next to U1.2 (138.99, 49.75)
    p.place_exact("SW2", 108.5, 54.8, 0.0)
    p.place_exact("SW1", 108.5, 63.8, 0.0)
    for ref, ry in [("R21", 51.6), ("C29", 55.2), ("R23", 58.8), ("R24", 62.4), ("R22", 66.0)]:
        p.place_exact(ref, 116.2, ry, 90.0)
    for ref, ry in [("R125", 55.2), ("R25", 62.8), ("R26", 66.2)]:
        p.place_exact(ref, 119.2, ry, 90.0)
    p.place_exact("C26", 135.2, 46.2, 90.0)
    p.place_exact("C27", 137.6, 46.2, 90.0)
    p.place_exact("C28", 139.8, 46.2, 90.0)

    # ==========================================================================
    # PHASE B: Auto-pack all supporting passives/diodes into their functional zones
    # ==========================================================================
    # Compressed PROFET support passives (CH1..CH8) — strictly isolated per channel column!
    for ch in range(1, 9):
        base_r = 51 + (ch - 1) * 4
        ch_refs = [f"R{base_r}", f"R{base_r+1}", f"R{base_r+2}", f"C{33+ch}", f"D{18+ch}", f"D{47+ch}"]
        if ch <= 6:
            zx0 = j_xs[ch - 1] - 8.5
            zx1 = j_xs[ch - 1] + 3.4
            p.pack_into_zones(ch_refs, [(zx0, 25.6, zx1, 34.5), (zx0, 25.6, zx1, 36.2)], (0.0, 90.0))
        elif ch == 7:
            p.pack_into_zones(ch_refs, [(105.6, 35.4, 122.4, 43.4)], (90.0, 0.0))
        else:
            p.pack_into_zones(ch_refs, [(124.0, 35.4, 141.2, 43.4)], (90.0, 0.0))

    assert len(p.placed_boxes) == len(infos), f"Placed {len(p.placed_boxes)} != {len(infos)}"
    return p


def update_footprint_block(block: str, info: FootprintInfo) -> str:
    # 1. Replace footprint's top-level (at ...) line
    rot_str = format_angle(info.rot)
    new_at = f"\n\t\t(at {info.x} {info.y})" if rot_str is None else f"\n\t\t(at {info.x} {info.y} {rot_str})"
    block = re.sub(r'\n\t\t\(at\s+[-\d.]+\s+[-\d.]+(?:\s+[-\d.]+)?\)', new_at, block, count=1)

    # 2. Recompute every pad's global orientation idempotently from its canonical .kicad_mod angle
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

    # 3. Transform U1's embedded keepout polygon (stored in board-global coordinates in .kicad_pcb)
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
    # Remove any prior script-generated zones/silkscreen graphics by marking with specific UUIDs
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

    full_board = [(1.0, 1.0), (149.0, 1.0), (149.0, 99.0), (1.0, 99.0)]
    lines.append(poly_zone(gnd_id, "GND", "In1.Cu", full_board, priority=0, min_thickness=0.25, clearance=0.25))
    lines.append(poly_zone(gnd_id, "GND", "F.Cu", full_board, priority=0, min_thickness=0.25, clearance=0.25))
    lines.append(poly_zone(gnd_id, "GND", "B.Cu", full_board, priority=0, min_thickness=0.25, clearance=0.25))

    # In2.Cu power pours: +12V high-current bus & PROFET band + +3V3 logic island
    lines.append(poly_zone(v12_id, "+12V", "In2.Cu", [(2.0, 2.0), (148.0, 2.0), (148.0, 48.0), (2.0, 48.0)], priority=1, min_thickness=0.4, clearance=0.35))
    lines.append(poly_zone(v33_id, "+3V3", "In2.Cu", [(48.0, 49.0), (132.0, 49.0), (132.0, 74.0), (48.0, 74.0)], priority=1, min_thickness=0.25, clearance=0.25))

    # Silkscreen zone headers
    labels = [
        ("SwitchBot v1.0 Rev A", 21.0, 4.5, 1.5),
        ("+12V BATT", 16.0, 9.0, 1.2),
        ("GND", 16.0, 38.0, 1.2),
        ("OUT1-OUT8 (1-6:15A, 7-8:30A)", 85.0, 22.5, 1.0),
        ("STATUS", 67.0, 49.0, 1.0),
        ("USB-C", 13.0, 70.0, 1.0),
        ("INPUTS / KAC-001 + IGN", 34.0, 97.8, 1.1),
        ("CAN-IHS", 61.0, 97.8, 1.1),
        ("ADDR RGB1/2", 81.0, 97.8, 1.1),
        ("12V RGBW", 132.0, 91.5, 1.1),
    ]
    for txt, lx, ly, sz in labels:
        lines.append(f"""\t(gr_text "{txt}"
\t\t(at {lx} {ly} 0)
\t\t(layer "F.SilkS")
\t\t(uuid "{uid(f'silk_{txt}')}")
\t\t(effects
\t\t\t(font
\t\t\t\t(size {sz} {sz})
\t\t\t\t(thickness 0.2)
\t\t\t)
\t\t)
\t)""")

    return "\n".join(lines)


def main() -> None:
    txt = PCB_PATH.read_text(encoding="utf-8")

    # Strip previous script-generated zones and gr_texts if re-running
    txt = re.sub(r'\n\t\(zone\n.*?\n\t\)', '', txt, flags=re.S)
    txt = re.sub(r'\n\t\(gr_text ".*?\n\t\)', '', txt, flags=re.S)

    nets = {name: int(num) for num, name in re.findall(r'^\t\(net (\d+) "([^"]*)"\)', txt, re.M)}

    parts = re.split(r'(?=\n\t\(footprint )', txt)
    header = parts[0]
    fp_blocks = parts[1:]
    # Last block ends with "\n\t(embedded_fonts no)\n)" or "\n)"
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

    out_txt = header + "".join(new_blocks) + "\n" + zones_silk + tail
    PCB_PATH.write_text(out_txt, encoding="utf-8")
    print(f"Successfully placed {len(placer.placed_boxes)} footprints and added 4-layer copper zones to {PCB_PATH}")


if __name__ == "__main__":
    main()
