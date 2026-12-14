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


BOARD_W = 99.0
BOARD_H = 96.0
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
    # PHASE A: Anchor components on 99.0 x 96.0 mm Rev C Automotive-Hardened PCB
    # ==========================================================================
    # 0. M3 mounting holes (4.5 mm corner inset -> 90.0 x 87.0 mm symmetric grid)
    for href, hx, hy in [
        ("H1", 4.5, 4.5),
        ("H2", 94.5, 4.5),
        ("H3", 4.5, 91.5),
        ("H4", 94.5, 91.5),
    ]:
        p.place_exact(href, hx, hy, 0.0)

    # 1. Right RF Zone: U1 (ESP32-S3-WROOM-1-N8, rot=270, antenna flush at x=99.0)
    p.place_exact("U1", 86.25, 48.0, 270.0, allow_edge_crtyd=True)
    # Bypass caps & EN RC network adjacent to U1.2 (+3V3) and U1.3 (EN)
    p.place_exact("C31", 87.2, 35.6, 0.0)
    p.place_exact("C32", 83.4, 35.6, 90.0)
    p.place_exact("C33", 81.4, 35.6, 90.0)
    p.place_exact("C34", 79.1, 35.6, 90.0)
    p.place_exact("R33", 76.7, 35.6, 90.0)
    p.place_exact("R34", 74.7, 35.6, 90.0)

    # 2. Top Edge Single Dual-Row Outputs (J3 2x5 OUT 1-10) + 10x NCV8402ASTT1G SmartFETs
    p.place_exact("J3", 22.0, 9.45, 0.0, allow_edge_crtyd=True)   # x=[18.38..37.62], y=[0.00..13.70]

    # Side-emitting status LEDs (PWR, CAN, HB) along Left Edge below USB-C (rot=90 -> lens faces LEFT out x=0.0)
    for idx, (lref, rref) in enumerate([("LED29", "R32"), ("LED31", "R42"), ("LED32", "R43")]):
        ly = round(58.0 + idx * 6.0, 2)
        p.place_exact(lref, 1.35, ly, 90.0, allow_edge_crtyd=True)
        p.place_exact(rref, 4.6, ly, 0.0)

    out_xs = [round(13.0 + i * 7.8, 2) for i in range(5)] + [round(52.2 + i * 7.8, 2) for i in range(5)]
    for idx, cx in enumerate(out_xs):
        ch = idx + 1
        base_r = 44 + idx * 3
        p.place_exact(f"Q{ch}", cx, 19.2, 90.0)                          # NCV8402ASTT1G Drain Tab UP toward J3
        p.place_exact(f"LED{33 + idx}", cx, 25.4, 0.0)                  # Green HW-truth ON LED
        p.place_exact(f"R{base_r}", round(cx - 2.0, 2), 28.5, 90.0)     # 100k PD
        p.place_exact(f"R{base_r + 1}", cx, 28.5, 90.0)                 # 1k gate R
        p.place_exact(f"R{base_r + 2}", round(cx + 2.0, 2), 28.5, 90.0) # 1.2k LED R

    # 3x SN74AHCT125DR 5.00V Quad Gate Buffers directly below OUT1-10 LED/R row
    p.place_exact("U16", 20.0, 34.8, 270.0)
    p.place_exact("C36", 26.2, 34.8, 90.0)
    p.place_exact("U17", 41.0, 34.8, 270.0)
    p.place_exact("C37", 47.2, 34.8, 90.0)
    p.place_exact("U18", 60.0, 34.8, 270.0)
    p.place_exact("C38", 66.2, 34.8, 90.0)

    # 3. Left Edge: USB-C (J16) & ESD/CC + VBATT_SENSE (clear below U16 left)
    p.place_exact("J16", 3.8, 48.0, 270.0, allow_edge_crtyd=True)
    p.place_exact("R8", 11.4, 34.2, 0.0)
    p.place_exact("R9", 11.4, 36.4, 0.0)
    p.place_exact("C22", 11.4, 38.6, 0.0)
    p.place_exact("D16", 11.8, 41.5, 0.0)
    p.place_exact("R6", 11.4, 44.8, 0.0)
    p.place_exact("R7", 11.4, 47.0, 0.0)
    p.place_exact("D14", 11.8, 50.2, 0.0)
    p.place_exact("D37", 18.0, 50.0, 0.0)

    # 4. Bottom Edge Dual-Row Pluggable Micro-Fit 3.0 Headers (6.18-6.28mm gaps; rot=180 -> mating face y=96.0)
    p.place_exact("J1", 14.0, 86.55, 180.0, allow_edge_crtyd=True)   # x=[9.64..18.36], y=[82.30..95.97]
    p.place_exact("J11", 43.9, 86.55, 180.0, allow_edge_crtyd=True)  # x=[24.54..48.26], y=[82.30..95.97]
    p.place_exact("J12", 61.9, 86.55, 180.0, allow_edge_crtyd=True)  # x=[54.54..66.26], y=[82.30..95.97]
    p.place_exact("J13", 82.9, 86.55, 180.0, allow_edge_crtyd=True)  # x=[72.54..87.26], y=[82.30..95.97]

    # 5. Power Entry (J1 -> D1 SM8S28CA DO-218AB -> F1 1.5A 60V PTC -> D31 B360A-13-F -> 100% X7R 1206 Buck Tree)
    p.place_exact("D1", 15.4, 73.2, 90.0)
    p.place_exact("F1", 15.4, 60.4, 0.0)
    p.place_exact("D31", 15.4, 54.4, 180.0)
    p.place_exact("C1", 23.0, 61.6, 90.0)    # 10uF 50V X7R 1206
    p.place_exact("C2", 23.0, 56.2, 90.0)    # 10uF 50V X7R 1206
    p.place_exact("C3", 23.0, 51.6, 90.0)
    p.place_exact("C4", 25.7, 46.8, 90.0)    # 10uF 50V X7R 1206
    p.place_exact("C5", 28.0, 46.2, 90.0)
    p.place_exact("U2", 33.4, 46.8, 0.0)     # LMR36520ADDAR
    p.place_exact("R3", 29.8, 41.4, 90.0)
    p.place_exact("C7", 32.0, 41.4, 90.0)    # 1uF 50V X7R 0805 Basic
    p.place_exact("C6", 34.4, 41.4, 90.0)
    p.place_exact("R1", 38.2, 41.4, 0.0)
    p.place_exact("R2", 41.8, 41.4, 0.0)
    p.place_exact("L1", 41.8, 46.8, 0.0)     # SWPA6045S100MT
    p.place_exact("C8", 29.8, 53.0, 0.0)     # 10uF 50V X7R 1206
    p.place_exact("C9", 35.0, 53.0, 0.0)     # 10uF 50V X7R 1206
    p.place_exact("C10", 40.2, 53.0, 0.0)    # 10uF 50V X7R 1206
    p.place_exact("D36", 46.8, 53.0, 0.0)    # SS34 ORing
    p.place_exact("C12", 29.8, 57.6, 0.0)    # 10uF 50V X7R 1206
    p.place_exact("U3", 36.2, 58.2, 180.0)   # TLV62569DBVR
    p.place_exact("L2", 41.8, 58.6, 0.0)     # SWPA4018S2R2MT
    p.place_exact("C13", 47.4, 57.6, 0.0)    # 10uF 50V X7R 1206
    p.place_exact("C15", 47.4, 60.4, 0.0)    # 10uF 50V X7R 1206
    p.place_exact("C14", 47.4, 48.2, 0.0)
    p.place_exact("R4", 47.2, 44.8, 0.0)
    p.place_exact("R5", 47.2, 42.6, 0.0)
    p.place_exact("Q11", 51.8, 41.4, 0.0)
    p.place_exact("R31", 51.8, 45.2, 0.0)
    p.place_exact("C11", 51.8, 47.4, 0.0)

    # 6. Universal Inputs Straight Rows (no staggering): 1k 1206 (y=78.4) -> SMAJ28CA (y=72.2) -> BAV99 (y=66.2)
    surge_rs = ["R110", "R102", "R98", "R94", "R90", "R86", "R82", "R78", "R74"]
    tvs_refs = ["D11", "D10", "D9", "D8", "D7", "D6", "D5", "D4", "D3"]
    bav_refs = ["D69", "D63", "D62", "D61", "D60", "D59", "D58", "D57", "D56"]
    for idx, (sr, tr, br) in enumerate(zip(surge_rs, tvs_refs, bav_refs)):
        p.place_exact(sr, round(24.5 + idx * 3.20, 2), 78.4, 90.0)
        p.place_exact(tr, round(23.6 + idx * 3.88, 2), 72.2, 90.0)
        p.place_exact(br, round(23.6 + idx * 3.88, 2), 66.2, 90.0)

    # 7. ISO 11898-3 CAN-IHS above J12 (U19 AHCT125, U14 TJA1055T/3/1J, R121 5.1k PU, L3 ACT45B-510, D15 PESD2CAN, 100pF C0G)
    p.place_exact("L3", 61.2, 78.6, 0.0)
    p.place_exact("C55", 56.2, 78.6, 90.0)
    p.place_exact("C56", 66.2, 74.6, 0.0)
    p.place_exact("D15", 67.2, 79.2, 90.0)
    p.place_exact("R123", 59.2, 74.6, 0.0)
    p.place_exact("R124", 62.6, 74.6, 0.0)
    p.place_exact("U14", 62.6, 69.2, 270.0)
    p.place_exact("R121", 58.6, 63.6, 0.0)
    p.place_exact("C53", 62.2, 63.6, 0.0)
    p.place_exact("C54", 65.8, 63.6, 0.0)
    p.place_exact("R120", 53.6, 54.4, 0.0)
    p.place_exact("U19", 61.0, 58.8, 270.0)
    p.place_exact("C52", 54.0, 58.8, 90.0)

    # 8. Dual Short-Proof Fast 5V RGB above J13 (400R 1206 -> 4x US1M + 4.60V CJ431/BCP53 active shunt + SMBJ6.0A -> 50mA 60V PTC + Q12)
    p.place_exact("F2", 73.8, 79.6, 270.0)
    p.place_exact("F3", 81.8, 79.6, 270.0)
    p.place_exact("D70", 72.2, 73.0, 270.0)
    p.place_exact("D71", 76.2, 73.0, 270.0)
    p.place_exact("D72", 80.2, 73.0, 270.0)
    p.place_exact("D73", 84.2, 73.0, 270.0)
    p.place_exact("D12", 89.2, 70.6, 270.0)
    p.place_exact("Q16", 92.4, 79.0, 0.0)
    p.place_exact("R125", 72.0, 66.8, 90.0)
    p.place_exact("R127", 75.6, 66.8, 90.0)
    p.place_exact("R126", 80.0, 66.8, 90.0)
    p.place_exact("R128", 83.6, 66.8, 90.0)
    p.place_exact("U20", 88.8, 60.5, 0.0)
    p.place_exact("Q12", 88.8, 64.5, 0.0)
    p.place_exact("R117", 70.4, 63.4, 0.0)
    p.place_exact("R118", 74.0, 63.4, 0.0)
    p.place_exact("R119", 77.6, 63.4, 0.0)

    # 9. MCU Core Controls, MUX (U15) & Sziklai V_ADC_CLAMP
    p.place_exact("SW2", 69.2, 42.6, 90.0)   # RESET
    p.place_exact("SW1", 69.2, 51.0, 90.0)   # BOOT
    p.place_exact("U15", 60.0, 46.0, 0.0)    # CD74HC4051M96
    p.place_exact("C35", 54.2, 50.0, 90.0)
    p.place_exact("Q14", 73.5, 60.5, 0.0)
    p.place_exact("Q13", 78.5, 60.5, 0.0)
    p.place_exact("Q15", 83.5, 60.5, 0.0)

    # ==========================================================================
    # ==========================================================================
    # PHASE B: Auto-pack MCU passives & input dividers cleanly
    # ==========================================================================
    # MCU boot/MUX/RGB resistors (R36..R41, R35) aligned in one horizontal row
    for idx, rref in enumerate(["R36", "R37", "R38", "R39", "R40", "R41", "R35"]):
        p.place_exact(rref, round(66.7 + idx * 3.5, 2), 31.30, 0.0)

    # Input/IGN/Clamp passives (C39..C46, C49..C51, R111..R116)
    p.pack_into_zones(
        [f"C{39 + i}" for i in range(8)]
        + ["C49", "C50", "C51", "R111", "R112", "R113", "R114", "R115", "R116"],
        [(20.0, 62.5, 58.0, 80.2), (49.5, 38.5, 66.0, 57.5), (71.8, 57.4, 86.0, 62.5), (5.5, 24.0, 21.5, 42.0)],
        (90.0, 0.0),
        step=0.25,
    )

    # Active 4.60V RGB shunt passives (R129..R132, C57..C58) cleanly near U20/Q16/D12
    p.pack_into_zones(
        ["R129", "R130", "R131", "R132", "C57", "C58"],
        [(88.0, 82.8, 97.5, 87.8), (65.5, 65.5, 70.2, 81.0), (85.5, 58.0, 91.5, 67.5)],
        (0.0, 90.0),
        step=0.25,
    )

    # Input 3-resistor dividers (8 channels x 3 0603 resistors: R75..77, R79..81, ..., R103..105)
    for ch in range(8):
        rbase = 75 + 4 * ch
        div_refs = [f"R{rbase}", f"R{rbase + 1}", f"R{rbase + 2}"]
        p.pack_into_zones(
            div_refs,
            [(20.0, 60.5, 58.0, 80.2), (49.5, 38.5, 66.0, 57.5), (5.5, 12.0, 14.0, 33.5), (68.0, 56.5, 92.5, 84.5)],
            (90.0, 0.0),
            step=0.25,
        )

    unplaced = sorted(set(infos.keys()) - set(p.placed_boxes.keys()))
    assert not unplaced, f"Unplaced footprints ({len(unplaced)}): {unplaced}"
    return p


def build_edge_cuts_outline() -> str:
    """Return canonical 99.0 x 96.0 mm rounded-corner Edge.Cuts outline (R = 2 mm)."""
    return """\t(gr_line
\t\t(start 2 0)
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
\t\t(mid 98.4142 0.5858)
\t\t(end 99 2)
\t\t(stroke
\t\t\t(width 0.1)
\t\t\t(type solid)
\t\t)
\t\t(layer "Edge.Cuts")
\t\t(uuid "e0000001-0000-4000-8000-000000000002")
\t)
\t(gr_line
\t\t(start 99 2)
\t\t(end 99 94)
\t\t(stroke
\t\t\t(width 0.1)
\t\t\t(type solid)
\t\t)
\t\t(layer "Edge.Cuts")
\t\t(uuid "e0000001-0000-4000-8000-000000000003")
\t)
\t(gr_arc
\t\t(start 99 94)
\t\t(mid 98.4142 95.4142)
\t\t(end 97 96)
\t\t(stroke
\t\t\t(width 0.1)
\t\t\t(type solid)
\t\t)
\t\t(layer "Edge.Cuts")
\t\t(uuid "e0000001-0000-4000-8000-000000000004")
\t)
\t(gr_line
\t\t(start 97 96)
\t\t(end 2 96)
\t\t(stroke
\t\t\t(width 0.1)
\t\t\t(type solid)
\t\t)
\t\t(layer "Edge.Cuts")
\t\t(uuid "e0000001-0000-4000-8000-000000000005")
\t)
\t(gr_arc
\t\t(start 2 96)
\t\t(mid 0.5858 95.4142)
\t\t(end 0 94)
\t\t(stroke
\t\t\t(width 0.1)
\t\t\t(type solid)
\t\t)
\t\t(layer "Edge.Cuts")
\t\t(uuid "e0000001-0000-4000-8000-000000000006")
\t)
\t(gr_line
\t\t(start 0 94)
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

    full_board = [(1.0, 1.0), (98.0, 1.0), (98.0, 95.0), (1.0, 95.0)]
    lines.append(poly_zone(gnd_id, "GND", "In1.Cu", full_board, priority=0, min_thickness=0.25, clearance=0.25))
    lines.append(poly_zone(gnd_id, "GND", "F.Cu", full_board, priority=0, min_thickness=0.25, clearance=0.25))
    lines.append(poly_zone(gnd_id, "GND", "B.Cu", full_board, priority=0, min_thickness=0.25, clearance=0.25))

    lines.append(poly_zone(v33_id, "+3V3", "In2.Cu", [(1.5, 1.5), (92.5, 1.5), (92.5, 94.5), (1.5, 94.5)], priority=1, min_thickness=0.25, clearance=0.25))
    lines.append(poly_zone(v5_id, "V_5V_SYS", "In2.Cu", [(27.5, 49.0), (46.0, 49.0), (46.0, 61.0), (27.5, 61.0)], priority=2, min_thickness=0.35, clearance=0.3))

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
