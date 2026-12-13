#!/usr/bin/env python3
"""Clean up PCB silkscreen (F.SilkS & B.SilkS) for SwitchBot v1.0 Rev B (100x100mm) with zero body/pad/silk collisions."""

from __future__ import annotations
import math
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pcbnew

HW_DIR = Path(__file__).resolve().parent.parent
PCB_PATH = HW_DIR / "switchbot.kicad_pcb"

BOARD_W = 100.0
BOARD_H = 100.0
EDGE_MARGIN = 0.50
PAD_MARGIN = 0.14
BODY_MARGIN = 0.12
SILK_MARGIN = 0.02
TEXT_MARGIN = 0.00
MAX_REF_DIST_MM = 3.2

KEEP_REF_PREFIXES = ("U", "F", "L", "JP", "Q")
KEEP_REF_EXACT = {"C1", "D1", "RT1"}
SKIP_REF_PREFIXES = ("H", "LED", "R", "SW", "J")
SKIP_REF_EXACT = {"JP1", "L3", "Q1", "Q2", "Q3", "Q4", "U15", "U16", "U17", "U18"}

Box = Tuple[float, float, float, float]


def mm(val: float) -> int:
    return int(pcbnew.FromMM(val))


def box_from_eda(bb: pcbnew.BOX2I, pad: float = 0.0) -> Box:
    return (
        pcbnew.ToMM(bb.GetLeft()) - pad,
        pcbnew.ToMM(bb.GetTop()) - pad,
        pcbnew.ToMM(bb.GetRight()) + pad,
        pcbnew.ToMM(bb.GetBottom()) + pad,
    )


def fab_box(fp: pcbnew.FOOTPRINT, pad: float = 0.0) -> Box:
    """Return union of footprint F.Fab shape geometry ONLY (excluding PCB_TEXT), or GetBoundingBox fallback."""
    boxes = [
        g.GetBoundingBox()
        for g in fp.GraphicalItems()
        if g.GetLayer() == pcbnew.F_Fab and g.Type() != pcbnew.PCB_TEXT_T
    ]
    if boxes:
        return (
            min(pcbnew.ToMM(b.GetLeft()) for b in boxes) - pad,
            min(pcbnew.ToMM(b.GetTop()) for b in boxes) - pad,
            max(pcbnew.ToMM(b.GetRight()) for b in boxes) + pad,
            max(pcbnew.ToMM(b.GetBottom()) for b in boxes) + pad,
        )
    return box_from_eda(fp.GetBoundingBox(False, False), pad)


def crtyd_box(fp: pcbnew.FOOTPRINT) -> Optional[Box]:
    boxes = [
        g.GetBoundingBox()
        for g in fp.GraphicalItems()
        if g.GetLayer() == pcbnew.F_CrtYd and g.Type() != pcbnew.PCB_TEXT_T
    ]
    if not boxes:
        return None
    return (
        min(pcbnew.ToMM(b.GetLeft()) for b in boxes),
        min(pcbnew.ToMM(b.GetTop()) for b in boxes),
        max(pcbnew.ToMM(b.GetRight()) for b in boxes),
        max(pcbnew.ToMM(b.GetBottom()) for b in boxes),
    )


def configure_text_style(txt: pcbnew.EDA_TEXT, height_mm: float = 0.85, thickness_mm: float = 0.15) -> None:
    txt.SetTextSize(pcbnew.VECTOR2I(mm(height_mm), mm(height_mm)))
    txt.SetTextThickness(mm(thickness_mm))
    txt.SetBold(False)
    txt.SetItalic(False)


def clean_fab_assembly_text(board: pcbnew.BOARD) -> None:
    """Center and auto-scale every footprint's F.Fab reference text strictly inside its own F.Fab body."""
    adjusted = 0
    for fp in board.GetFootprints():
        body = fab_box(fp, 0.0)
        w = body[2] - body[0]
        h = body[3] - body[1]
        cx = (body[0] + body[2]) / 2.0
        cy = (body[1] + body[3]) / 2.0
        rot = 90.0 if h > w * 1.25 else 0.0

        for g in fp.GraphicalItems():
            if g.GetLayer() != pcbnew.F_Fab or g.Type() != pcbnew.PCB_TEXT_T:
                continue
            g.SetPosition(pcbnew.VECTOR2I(mm(cx), mm(cy)))
            g.SetTextAngleDegrees(rot)
            margin = 0.10 if min(w, h) >= 1.5 else 0.04
            for h_mm in (0.95, 0.85, 0.75, 0.65, 0.55, 0.45, 0.38, 0.32, 0.26):
                configure_text_style(g, h_mm, max(0.05, round(h_mm * 0.16, 2)))
                bb = box_from_eda(g.GetBoundingBox(), 0.0)
                if (
                    bb[0] >= body[0] + margin
                    and bb[1] >= body[1] + margin
                    and bb[2] <= body[2] - margin
                    and bb[3] <= body[3] - margin
                ):
                    break
            adjusted += 1
    print(f"Cleaned F.Fab assembly text on {adjusted} footprint labels (all centered inside own F.Fab body).")


def boxes_overlap(a: Box, b: Box) -> bool:
    return not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1])


def box_distance(a: Box, b: Box) -> float:
    dx = max(0.0, b[0] - a[2], a[0] - b[2])
    dy = max(0.0, b[1] - a[3], a[1] - b[3])
    return math.hypot(dx, dy)


def inside_board(b: Box) -> bool:
    return (
        b[0] >= EDGE_MARGIN
        and b[1] >= EDGE_MARGIN
        and b[2] <= BOARD_W - EDGE_MARGIN
        and b[3] <= BOARD_H - EDGE_MARGIN
    )


def collect_obstacles(board: pcbnew.BOARD) -> Tuple[List[Box], List[Tuple[str, Box]]]:
    """Collect pads, F.Fab physical component bodies, F.SilkS graphics, mounting holes, and dynamic U1 antenna keepout."""
    obs: List[Box] = []
    bodies: List[Tuple[str, Box]] = []

    for fp in board.GetFootprints():
        ref = fp.GetReference()
        body = fab_box(fp, 0.0)
        bodies.append((ref, body))
        obs.append((body[0] - BODY_MARGIN, body[1] - BODY_MARGIN, body[2] + BODY_MARGIN, body[3] + BODY_MARGIN))

        for p in fp.Pads():
            if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH or p.IsOnLayer(pcbnew.F_Mask) or p.IsOnLayer(pcbnew.F_Cu):
                obs.append(box_from_eda(p.GetBoundingBox(), PAD_MARGIN))

        for g in fp.GraphicalItems():
            if g.GetLayer() == pcbnew.F_SilkS:
                obs.append(box_from_eda(g.GetBoundingBox(), SILK_MARGIN))

    for href in ("H1", "H2", "H3", "H4"):
        fp = board.FindFootprintByReference(href)
        if fp:
            obs.append(box_from_eda(fp.GetBoundingBox(False, False), 0.45))

    u1 = board.FindFootprintByReference("U1")
    if u1 is not None:
        u1p = u1.GetPosition()
        u1x, u1y = pcbnew.ToMM(u1p.x), pcbnew.ToMM(u1p.y)
        obs.append((u1x + 6.72, u1y - 24.02, BOARD_W, u1y + 24.03))
    return obs, bodies


def is_free(box: Box, obstacles: List[Box], placed: List[Box], check_edge: bool = True) -> bool:
    if check_edge and not inside_board(box):
        return False
    for o in obstacles:
        if boxes_overlap(box, o):
            return False
    for p in placed:
        if boxes_overlap(box, p):
            return False
    return True


def try_place_text(
    txt: pcbnew.EDA_TEXT,
    cx: float,
    cy: float,
    candidates: List[Tuple[float, float, float]],
    obstacles: List[Box],
    placed: List[Box],
    owner_body: Optional[Box] = None,
    max_dist: Optional[float] = None,
) -> Optional[Box]:
    for dx, dy, rot_deg in candidates:
        txt.SetPosition(pcbnew.VECTOR2I(mm(cx + dx), mm(cy + dy)))
        txt.SetTextAngleDegrees(rot_deg)
        raw_bb = box_from_eda(txt.GetBoundingBox(), 0.0)
        if not inside_board(raw_bb):
            continue
        if owner_body is not None and max_dist is not None:
            if box_distance(raw_bb, owner_body) > max_dist:
                continue
        padded_bb = (
            raw_bb[0] - TEXT_MARGIN,
            raw_bb[1] - TEXT_MARGIN,
            raw_bb[2] + TEXT_MARGIN,
            raw_bb[3] + TEXT_MARGIN,
        )
        if is_free(padded_bb, obstacles, placed, check_edge=False):
            return padded_bb
    return None


def add_terminal_pin_cues(
    board: pcbnew.BOARD,
    add_label_fn,
) -> None:
    """Derive terminal block signal/polarity pin cues directly from footprint pad nets and positions."""
    # J3 PROFET CH1..CH6: 'F'/'O' directly above LED35..48 (y=13.93), channel '1'..'6' between each LED pair (ux, 16.2)
    for ch in range(1, 7):
        ux = 31.6 + (ch - 1) * 6.50
        v_offs = [(0, 0, 0), (0, -0.02, 0), (0, 0.02, 0), (0, -0.05, 0), (0, 0.05, 0)]
        add_label_fn("F", round(ux - 2.00, 2), 13.93, height_mm=0.80, thick_mm=0.14, offsets=v_offs, required=True)
        add_label_fn(str(ch), round(ux, 2), 16.20, height_mm=0.80, thick_mm=0.14, offsets=v_offs, required=True)
        add_label_fn("O", round(ux + 2.00, 2), 13.93, height_mm=0.80, thick_mm=0.14, offsets=v_offs, required=True)

    # J4 PROFET CH7..CH8: 'F 7 O' and 'F 8 O' directly above LED41/49 & LED42/50 (y=14.92)
    ch78_offs = [(0, 0, 0), (0, -0.12, 0), (0, 0.12, 0), (0, -0.25, 0), (0, 0.25, 0)]
    for ch, fx, cx, ox in ((7, 70.5, 72.5, 74.5), (8, 82.0, 84.0, 86.0)):
        add_label_fn("F", fx, 14.92, height_mm=0.80, thick_mm=0.14, offsets=ch78_offs, required=True)
        add_label_fn(str(ch), cx, 14.92, height_mm=0.80, thick_mm=0.14, offsets=ch78_offs, required=True)
        add_label_fn("O", ox, 14.92, height_mm=0.80, thick_mm=0.14, offsets=ch78_offs, required=True)

    # J11 Inputs + Ignition + GND directly above housing (y=89.50)
    j11_count = 0
    j11 = board.FindFootprintByReference("J11")
    if j11:
        in_offs = [(0, 0, 0), (0, -0.10, 0), (0, 0.10, 0), (0, -0.20, 0), (0, 0.20, 0)]
        for p in sorted(j11.Pads(), key=lambda pad: pad.GetPosition().x):
            net = p.GetNetname()
            px = pcbnew.ToMM(p.GetPosition().x)
            if "IGN_TERM" in net:
                cue = "IGN"
            elif net == "GND":
                cue = "G"
            else:
                m = re.search(r"IN_(?:TERM_)?(\d+)", net)
                cue = m.group(1) if m else ""
            if cue:
                add_label_fn(cue, px, 89.50, height_mm=0.80, thick_mm=0.14, offsets=in_offs, required=True)
                j11_count += 1
    assert j11_count == 10, f"Expected 10 J11 pin cues, got {j11_count}"

    # J12 CAN-IHS: H, L, G directly above housing (y=89.30)
    j12_count = 0
    j12 = board.FindFootprintByReference("J12")
    if j12:
        can_offs = [(0, 0, 0), (0, -0.15, 0), (0, 0.15, 0)]
        for p in sorted(j12.Pads(), key=lambda pad: pad.GetPosition().x):
            net = p.GetNetname()
            px = pcbnew.ToMM(p.GetPosition().x)
            cue = "H" if "CAN_BUS_H" in net else ("L" if "CAN_BUS_L" in net else ("G" if net == "GND" else ""))
            if cue:
                add_label_fn(cue, px, 89.30, height_mm=0.80, thick_mm=0.14, offsets=can_offs, required=True)
                j12_count += 1
    assert j12_count == 3, f"Expected 3 J12 pin cues, got {j12_count}"

    # J13 Dual 5V Addr RGB (Left edge, rot=270): 5V D G 5V D G in corridor right of housing (x=9.28)
    j13_count = 0
    j13 = board.FindFootprintByReference("J13")
    if j13:
        rgb5_offs = [
            (-0.06, 0, 90.0), (-0.04, 0, 90.0), (-0.08, 0, 90.0),
            (0, 0, 90.0), (-0.12, 0, 90.0), (0.12, 0, 90.0), (0.24, 0, 90.0), (0.36, 0, 90.0),
            (0.08, 1.2, 90.0), (0.15, 1.4, 90.0), (0.08, -1.2, 90.0), (0.08, 1.6, 90.0),
        ]
        for p in sorted(j13.Pads(), key=lambda pad: pad.GetPosition().y):
            net = p.GetNetname()
            py = pcbnew.ToMM(p.GetPosition().y)
            cue = "5V" if "5V" in net else ("G" if net == "GND" else "D")
            add_label_fn(cue, 9.28, py, height_mm=0.80, thick_mm=0.14, offsets=rgb5_offs, required=True)
            j13_count += 1
    assert j13_count == 6, f"Expected 6 J13 pin cues, got {j13_count}"

    # J15 Analog 12V RGBW: 12V R- G- B- W- directly above housing (y=87.15)
    j15_count = 0
    j15 = board.FindFootprintByReference("J15")
    if j15:
        rgbw_offs = [(0, 0, 0), (0, -0.15, 0), (0, 0.15, 0), (0, -0.30, 0), (0, 0.30, 0)]
        for p in sorted(j15.Pads(), key=lambda pad: pad.GetPosition().x):
            net = p.GetNetname()
            px = pcbnew.ToMM(p.GetPosition().x)
            cue = (
                "12V" if "V_12V_RGBW" in net else
                "R-" if "RGBW_R_N" in net else
                "G-" if "RGBW_G_N" in net else
                "B-" if "RGBW_B_N" in net else
                "W-" if "RGBW_W_N" in net else ""
            )
            if cue:
                add_label_fn(cue, px, 87.15, height_mm=0.80, thick_mm=0.14, offsets=rgbw_offs, required=True)
                j15_count += 1
    assert j15_count == 5, f"Expected 5 J15 pin cues, got {j15_count}"


def self_audit(board: pcbnew.BOARD, bodies: List[Tuple[str, Box]], obstacles: List[Box]) -> None:
    """Verify zero body collisions, zero text-to-text collisions, and bounded ref-to-part distances."""
    body_map: Dict[str, Box] = {ref: b for ref, b in bodies}
    visible_items: List[Tuple[str, Box]] = []
    errors: List[str] = []
    max_ref_dist = 0.0
    worst_ref = ""

    for d in board.GetDrawings():
        if d.Type() == pcbnew.PCB_TEXT_T and d.GetLayer() == pcbnew.F_SilkS:
            bb = box_from_eda(d.GetBoundingBox(), 0.0)
            visible_items.append((f"TEXT:{d.GetText()}", bb))

    for fp in board.GetFootprints():
        ref = fp.GetReference()
        rfield = fp.Reference()
        vfield = fp.Value()
        if vfield.IsVisible() and vfield.GetLayer() == pcbnew.F_SilkS:
            errors.append(f"Visible Value text on F.SilkS for {ref}")
        if rfield.IsVisible() and rfield.GetLayer() == pcbnew.F_SilkS:
            bb = box_from_eda(rfield.GetBoundingBox(), 0.0)
            visible_items.append((f"REF:{ref}", bb))
            dist = box_distance(bb, body_map[ref])
            if dist > max_ref_dist:
                max_ref_dist = dist
                worst_ref = ref
            if dist > MAX_REF_DIST_MM + 0.05:
                errors.append(f"Reference {ref} drifted {dist:.2f} mm from its body (> {MAX_REF_DIST_MM} mm)")

    shape_boxes: List[Box] = []
    for d in board.GetDrawings():
        if d.Type() == pcbnew.PCB_SHAPE_T and d.GetLayer() == pcbnew.F_SilkS:
            shape_boxes.append(box_from_eda(d.GetBoundingBox(), 0.02))

    for idx, (label, bb) in enumerate(visible_items):
        if not inside_board(bb):
            errors.append(f"{label} {bb} violates board EDGE_MARGIN={EDGE_MARGIN}")
        for b_ref, b_box in bodies:
            padded = (b_box[0] - 0.08, b_box[1] - 0.08, b_box[2] + 0.08, b_box[3] + 0.08)
            if boxes_overlap(bb, padded):
                errors.append(f"{label} {tuple(round(x, 2) for x in bb)} overlaps body of {b_ref} {tuple(round(x, 2) for x in b_box)}")
        for sb in shape_boxes:
            if boxes_overlap(bb, sb):
                errors.append(f"{label} {tuple(round(x, 2) for x in bb)} overlaps box segment {tuple(round(x, 2) for x in sb)}")
        for jdx in range(idx + 1, len(visible_items)):
            other_label, other_bb = visible_items[jdx]
            if boxes_overlap(bb, other_bb):
                errors.append(f"{label} overlaps {other_label}")

    print(f"Silkscreen self-audit: {len(visible_items)} visible texts; max ref distance = {max_ref_dist:.2f} mm ({worst_ref})")

    for fp in board.GetFootprints():
        ref = fp.GetReference()
        for g in fp.GraphicalItems():
            if g.GetLayer() == pcbnew.F_Fab and g.Type() == pcbnew.PCB_TEXT_T and g.IsVisible():
                tbb = box_from_eda(g.GetBoundingBox(), 0.0)
                for b_ref, b_box in bodies:
                    if b_ref != ref and boxes_overlap(tbb, b_box):
                        errors.append(f"F.Fab label on {ref} overlaps {b_ref} body")

    def _crtyd_circle(fp: pcbnew.FOOTPRINT) -> Optional[Tuple[float, float, float]]:
        items = [g for g in fp.GraphicalItems() if g.GetLayer() == pcbnew.F_CrtYd and g.Type() != pcbnew.PCB_TEXT_T]
        if len(items) == 1 and items[0].GetShape() == pcbnew.SHAPE_T_CIRCLE:
            bb = items[0].GetBoundingBox()
            return (
                (pcbnew.ToMM(bb.GetLeft()) + pcbnew.ToMM(bb.GetRight())) / 2.0,
                (pcbnew.ToMM(bb.GetTop()) + pcbnew.ToMM(bb.GetBottom())) / 2.0,
                (pcbnew.ToMM(bb.GetRight()) - pcbnew.ToMM(bb.GetLeft())) / 2.0,
            )
        return None

    fps = list(board.GetFootprints())
    for i in range(len(fps)):
        r1 = fps[i].GetReference()
        c1 = fab_box(fps[i], 0.0) if r1 == "U1" else crtyd_box(fps[i])
        if c1 is None:
            continue
        cir1 = _crtyd_circle(fps[i])
        for j in range(i + 1, len(fps)):
            r2 = fps[j].GetReference()
            c2 = fab_box(fps[j], 0.0) if r2 == "U1" else crtyd_box(fps[j])
            if not (c2 and boxes_overlap(c1, c2)):
                continue
            cir2 = _crtyd_circle(fps[j])
            if cir1 and cir2 and math.hypot(cir1[0] - cir2[0], cir1[1] - cir2[1]) >= cir1[2] + cir2[2]:
                continue
            errors.append(f"Courtyard overlap between {r1} and {r2}")

    if errors:
        for e in errors:
            print(f"AUDIT FAIL: {e}", file=sys.stderr)
        sys.exit(1)


def subtract_intervals_1d(lo: float, hi: float, blocked: List[Tuple[float, float]]) -> List[Tuple[float, float]]:
    if lo >= hi:
        return []
    spans = [(lo, hi)]
    for a, b in blocked:
        if b <= lo or a >= hi:
            continue
        nxt: List[Tuple[float, float]] = []
        for s, e in spans:
            if b <= s or a >= e:
                nxt.append((s, e))
            else:
                if a > s:
                    nxt.append((s, a))
                if b < e:
                    nxt.append((b, e))
        spans = nxt
    return [(s, e) for s, e in spans if (e - s) >= 0.70]


def draw_gapped_silk_edges(
    board: pcbnew.BOARD,
    edges: List[Tuple[float, float, float, float]],
    obstacles: List[Box],
    label_boxes: List[Box],
    line_w: float = 0.15,
) -> List[Box]:
    edge_clip = 0.45
    hw = line_w / 2.0 + 0.08
    drawn_boxes: List[Box] = []
    gap_boxes = list(obstacles) + [
        (b[0] - 0.22, b[1] - 0.22, b[2] + 0.22, b[3] + 0.22) for b in label_boxes
    ]

    for x1, y1, x2, y2 in edges:
        x1 = max(edge_clip, min(BOARD_W - edge_clip, x1))
        x2 = max(edge_clip, min(BOARD_W - edge_clip, x2))
        y1 = max(edge_clip, min(BOARD_H - edge_clip, y1))
        y2 = max(edge_clip, min(BOARD_H - edge_clip, y2))
        horiz = abs(y1 - y2) < 1e-6
        if horiz:
            y = y1
            lo, hi = min(x1, x2), max(x1, x2)
            blocked = [(b[0], b[2]) for b in gap_boxes if not (y + hw <= b[1] or y - hw >= b[3])]
            for s, e in subtract_intervals_1d(lo, hi, blocked):
                shp = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_SEGMENT)
                shp.SetLayer(pcbnew.F_SilkS)
                shp.SetWidth(mm(line_w))
                shp.SetStart(pcbnew.VECTOR2I(mm(s), mm(y)))
                shp.SetEnd(pcbnew.VECTOR2I(mm(e), mm(y)))
                board.Add(shp)
                drawn_boxes.append((s - hw - 0.08, y - hw - 0.08, e + hw + 0.08, y + hw + 0.08))
        else:
            x = x1
            lo, hi = min(y1, y2), max(y1, y2)
            blocked = [(b[1], b[3]) for b in gap_boxes if not (x + hw <= b[0] or x - hw >= b[2])]
            for s, e in subtract_intervals_1d(lo, hi, blocked):
                shp = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_SEGMENT)
                shp.SetLayer(pcbnew.F_SilkS)
                shp.SetWidth(mm(line_w))
                shp.SetStart(pcbnew.VECTOR2I(mm(x), mm(s)))
                shp.SetEnd(pcbnew.VECTOR2I(mm(x), mm(e)))
                board.Add(shp)
                drawn_boxes.append((x - hw - 0.08, s - hw - 0.08, x + hw + 0.08, e + hw + 0.08))
    return drawn_boxes


def poly_edges(pts: List[Tuple[float, float]]) -> List[Tuple[float, float, float, float]]:
    return [(pts[i][0], pts[i][1], pts[(i + 1) % len(pts)][0], pts[(i + 1) % len(pts)][1]) for i in range(len(pts))]


def rect_edges(x0: float, y0: float, x1: float, y1: float) -> List[Tuple[float, float, float, float]]:
    return poly_edges([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])


OSHW_SYMBOL_MOD = Path(
    "/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints/Symbol.pretty/OSHW-Symbol_13.4x12mm_SilkScreen.kicad_mod"
)


def build_oshw_gear(
    board: pcbnew.BOARD,
    layer: int,
    cx: float,
    cy: float,
    scale: float = 1.0,
    mirrored: bool = False,
) -> pcbnew.PCB_SHAPE:
    txt = OSHW_SYMBOL_MOD.read_text(encoding="utf-8")
    pts = [(float(x), float(y)) for x, y in re.findall(r"\(xy\s+([-\d.]+)\s+([-\d.]+)\)", txt)]
    if not pts:
        raise RuntimeError(f"Failed to parse OSHW polygon from {OSHW_SYMBOL_MOD}")
    sx = -scale if mirrored else scale
    gear = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_POLY)
    gear.SetLayer(layer)
    gear.SetFilled(True)
    gear.SetWidth(0)
    poly = gear.GetPolyShape()
    poly.NewOutline()
    for x, y in pts:
        poly.Append(mm(cx + x * sx), mm(cy + y * scale))
    board.Add(gear)
    return gear


def add_top_oshw_badge(
    board: pcbnew.BOARD,
    add_label_fn,
    obstacles: List[Box],
    placed_boxes: List[Box],
) -> None:
    """Place compact OSHW gear + GitHub URL + Texas tagline cleanly in open front corridors."""
    # Top-right corner between J3 & J4 (x=63..72, y=2..11) or under U1 (x=75..91, y=71..78)
    scale = 3.6 / 11.934
    gear = build_oshw_gear(board, pcbnew.F_SilkS, 88.2, 74.8, scale=scale, mirrored=False)
    gear_bb = box_from_eda(gear.GetBoundingBox(), 0.12)
    overlaps = [obs for obs in obstacles if boxes_overlap(gear_bb, obs)]
    if not overlaps and not any(boxes_overlap(gear_bb, pb) for pb in placed_boxes):
        obstacles.append(gear_bb)
    else:
        board.Delete(gear)

    add_label_fn(
        "github.com/dcgibbons/switchbot", 74.5, 72.2, height_mm=0.80, thick_mm=0.14,
        offsets=[(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (2.0, 0.0, 0.0), (-2.0, 0.0, 0.0), (0.0, 0.4, 0.0)],
        required=False,
    )
    add_label_fn(
        "Designed in Texas", 79.8, 76.8, height_mm=0.80, thick_mm=0.14,
        offsets=[(0.0, 0.0, 0.0), (-1.5, 0.0, 0.0), (0.0, -1.2, 0.0), (-1.5, -1.2, 0.0)],
        required=False,
    )


def add_bottom_oshw_badge(board: pcbnew.BOARD) -> None:
    """Place official OSHW gear logo and project attribution cleanly on B.SilkS (100x100mm)."""
    # Gear sits on visual left when viewing bottom (x=52.0, y=58.5) -> clear of U2.9 (y<=47.12) & B_Mask (x>=66.0)
    gear = build_oshw_gear(board, pcbnew.B_SilkS, 52.0, 58.5, scale=0.85, mirrored=True)

    # Six lines centered at x=28.5 (visual right of gear when viewing bottom, mirrored L->R)
    lines = [
        ("SwitchBot v1.0 Rev B", 28.5, 51.5, 1.30, 0.22),
        ("Open Source Hardware", 28.5, 54.5, 0.95, 0.16),
        ("github.com/dcgibbons/switchbot", 28.5, 57.3, 0.90, 0.15),
        ("Designed in Texas by Humans & Robots", 28.5, 60.1, 0.85, 0.15),
        ("MIT License (2026)", 28.5, 62.9, 0.90, 0.15),
        ("EXT 100A FUSE REQUIRED", 28.5, 65.9, 0.95, 0.16),
    ]
    bsilk_items: List[Tuple[str, Box]] = [("B.SilkS:OSHW_GEAR", box_from_eda(gear.GetBoundingBox(), 0.0))]
    for text, cx, cy, h_mm, t_mm in lines:
        t = pcbnew.PCB_TEXT(board)
        t.SetLayer(pcbnew.B_SilkS)
        t.SetMirrored(True)
        t.SetText(text)
        configure_text_style(t, h_mm, t_mm)
        t.SetPosition(pcbnew.VECTOR2I(mm(cx), mm(cy)))
        board.Add(t)
        bsilk_items.append((f"B.SilkS:{text}", box_from_eda(t.GetBoundingBox(), 0.0)))

    b_obstacles: List[Tuple[str, Box]] = []
    for d in board.GetDrawings():
        if d.GetLayer() == pcbnew.B_Mask:
            b_obstacles.append(("B.Mask", box_from_eda(d.GetBoundingBox(), 0.50)))
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        for p in fp.Pads():
            if p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH):
                b_obstacles.append((f"{ref}.{p.GetNumber()}", box_from_eda(p.GetBoundingBox(), 0.50)))

    for idx, (label, bb) in enumerate(bsilk_items):
        if not inside_board(bb):
            raise RuntimeError(f"{label} {bb} violates board margin")
        for obs_name, obs_bb in b_obstacles:
            if boxes_overlap(bb, obs_bb):
                raise RuntimeError(f"{label} {tuple(round(v, 2) for v in bb)} overlaps {obs_name} {tuple(round(v, 2) for v in obs_bb)}")
        for jdx in range(idx + 1, len(bsilk_items)):
            other_name, other_bb = bsilk_items[jdx]
            if boxes_overlap(bb, other_bb):
                raise RuntimeError(f"{label} overlaps {other_name}")

    print(f"Bottom B.SilkS OSHW badge: placed {len(bsilk_items)} items cleanly (0 B.Mask/THT collisions)")


def main() -> None:
    board = pcbnew.LoadBoard(str(PCB_PATH))

    # 0. Clean and center all F.Fab assembly text strictly inside each footprint's own body
    clean_fab_assembly_text(board)

    # 1. Remove all existing free PCB_TEXT and free PCB_SHAPE items on F.SilkS & B.SilkS (idempotent)
    for d in list(board.GetDrawings()):
        if d.Type() in (pcbnew.PCB_TEXT_T, pcbnew.PCB_SHAPE_T) and d.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS):
            board.Delete(d)

    # 1b. Move USB-C (J16) F.SilkS lines touching X=0 board edge (<0.35mm) to F.Fab
    j16_fp = board.FindFootprintByReference("J16")
    if j16_fp is not None:
        for gi in list(j16_fp.GraphicalItems()):
            if gi.GetLayer() == pcbnew.F_SilkS and hasattr(gi, "GetStart"):
                if pcbnew.ToMM(gi.GetStart().x) < 0.35 or pcbnew.ToMM(gi.GetEnd().x) < 0.35:
                    gi.SetLayer(pcbnew.F_Fab)

    # 2. Hide Value text; keep F.SilkS References on major ICs/power/fuses/inductors/MOSFETs
    kept_refs: List[pcbnew.FOOTPRINT] = []
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        rfield = fp.Reference()
        fp.Value().SetVisible(False)
        keep = (
            (ref in KEEP_REF_EXACT)
            or (ref.startswith("JP") and ref not in SKIP_REF_EXACT)
            or (
                ref.startswith(KEEP_REF_PREFIXES)
                and not ref.startswith(SKIP_REF_PREFIXES)
                and ref not in SKIP_REF_EXACT
            )
        )
        if keep:
            rfield.SetLayer(pcbnew.F_SilkS)
            rfield.SetVisible(True)
            configure_text_style(rfield, 0.80, 0.14)
            kept_refs.append(fp)
        else:
            rfield.SetVisible(False)

    obstacles, bodies = collect_obstacles(board)
    placed_boxes: List[Box] = []

    def add_silk_label(
        text: str,
        cx: float,
        cy: float,
        height_mm: float = 0.85,
        thick_mm: float = 0.15,
        offsets: Optional[List[Tuple[float, float, float]]] = None,
        required: bool = True,
    ) -> Optional[pcbnew.PCB_TEXT]:
        t = pcbnew.PCB_TEXT(board)
        t.SetLayer(pcbnew.F_SilkS)
        t.SetText(text)
        configure_text_style(t, height_mm, thick_mm)
        if offsets is None:
            offsets = [(0.0, 0.0, 0.0)]
            for r in (0.5, 1.0, 1.5, 2.2):
                for ang in range(0, 360, 30):
                    offsets.append((r * math.cos(math.radians(ang)), r * math.sin(math.radians(ang)), 0.0))
        box = try_place_text(t, cx, cy, offsets, obstacles, placed_boxes)
        if box is None:
            if required:
                raise RuntimeError(f"Could not place required silkscreen label '{text}' near ({cx:.2f}, {cy:.2f})")
            return None
        board.Add(t)
        placed_boxes.append(box)
        return t

    # 3. Functional user-facing silkscreen labels (100x100mm Rev B — all required!)
    add_silk_label(
        "SwitchBot v1.0 Rev B", 19.5, 2.4, height_mm=1.15, thick_mm=0.18,
        offsets=[(0, 0, 0), (0, -0.3, 0), (0, 0.3, 0), (0.5, 0, 0), (-0.5, 0, 0)],
        required=True,
    )
    add_silk_label(
        "+12V", 4.5, 11.0, height_mm=0.90, thick_mm=0.16,
        offsets=[(0, 0, 0), (0, 2.5, 0), (0, 4.0, 0), (0, -1.5, 0)],
        required=True,
    )
    add_silk_label(
        "GND", 4.5, 24.8, height_mm=0.90, thick_mm=0.16,
        offsets=[(0, 0, 0), (0, -2.5, 0), (0, 3.0, 0)],
        required=True,
    )
    add_silk_label(
        "+12V OUT", 67.6, 3.0, height_mm=0.80, thick_mm=0.14,
        offsets=[(0, 0, 0), (0, -0.4, 0), (0, 0.4, 0)],
        required=True,
    )
    add_silk_label(
        "CH1-6 15A", 64.2, 8.2, height_mm=0.80, thick_mm=0.14,
        offsets=[(0, 0, 90.0), (0.3, 0, 90.0), (-0.3, 0, 90.0), (0, -0.8, 90.0)],
        required=True,
    )
    add_silk_label(
        "CH7-8 30A", 71.0, 8.2, height_mm=0.80, thick_mm=0.14,
        offsets=[(0, 0, 90.0), (0.3, 0, 90.0), (-0.3, 0, 90.0), (0, -0.8, 90.0)],
        required=True,
    )
    add_silk_label(
        "F=FLT", 67.6, 6.2, height_mm=0.80, thick_mm=0.14,
        offsets=[(0, 0, 0), (0, -0.4, 0), (0, 0.4, 0)],
        required=True,
    )
    add_silk_label(
        "O=ON", 67.6, 8.4, height_mm=0.80, thick_mm=0.14,
        offsets=[(0, 0, 0), (0, 0.4, 0), (0, -0.4, 0)],
        required=True,
    )

    # System status LEDs: PWR CAN BLE FLT HB directly above LED29, 31..34 (pads y_min=42.70 -> label at y=41.65)
    sys_offs = [(0, 0, 0), (0, -0.15, 0), (0, 0.15, 0), (-0.4, 0, 0), (0.4, 0, 0), (0, -0.30, 0)]
    for lx, name in [(69.0, "PWR"), (73.4, "CAN"), (77.8, "BLE"), (82.2, "FLT"), (86.6, "HB")]:
        add_silk_label(name, lx, 41.65, height_mm=0.80, thick_mm=0.14, offsets=sys_offs, required=True)

    # Buttons (RESET=SW2, BOOT=SW1) directly above their switches
    add_silk_label(
        "RESET", 67.2, 50.15, height_mm=0.80, thick_mm=0.14,
        offsets=[(0, 0, 0), (0, -0.25, 0), (0, 0.25, 0), (-0.5, 0, 0), (0.5, 0, 0)],
        required=True,
    )
    add_silk_label(
        "BOOT", 67.2, 58.50, height_mm=0.80, thick_mm=0.14,
        offsets=[(0, 0, 0), (0, -0.25, 0), (0, 0.25, 0), (-0.5, 0, 0), (0.5, 0, 0)],
        required=True,
    )

    add_silk_label(
        "USB-C", 4.5, 33.4, height_mm=0.85, thick_mm=0.15,
        offsets=[(0, 0, 0), (0, 0.3, 0), (1.0, 0, 0), (0, -0.3, 0)],
        required=True,
    )
    add_silk_label(
        "5V RGB", 4.8, 49.0, height_mm=0.80, thick_mm=0.14,
        offsets=[(0, 0, 0), (0, -0.4, 0), (0, 0.4, 0), (0.5, 0, 0)],
        required=True,
    )
    add_silk_label(
        "INPUTS", 5.2, 89.2, height_mm=0.80, thick_mm=0.14,
        offsets=[(0, 0, 0), (0, -0.5, 0), (0, 0.5, 0), (3.5, 2.5, 90.0)],
        required=True,
    )
    add_silk_label(
        "CAN-IHS", 60.5, 83.0, height_mm=0.80, thick_mm=0.14,
        offsets=[(0, 0, 0), (0.4, 0, 0), (-0.4, 0, 0), (0, 0.2, 0), (0, -0.2, 0), (-11.0, 5.2, 90.0)],
        required=True,
    )
    add_silk_label(
        "TERM", 60.8, 74.8, height_mm=0.80, thick_mm=0.14,
        offsets=[(0, 0, 0), (0, 0.2, 0), (-2.6, 2.7, 90.0), (2.4, 2.7, 90.0), (0, -0.2, 0)],
        required=True,
    )
    add_silk_label(
        "12V RGBW", 82.5, 76.0, height_mm=0.80, thick_mm=0.14,
        offsets=[(0, 0, 0), (-1.5, 0, 0), (0, -0.6, 0), (0, 0.6, 0)],
        required=True,
    )
    add_silk_label(
        "ESP32-S3", 82.5, 72.0, height_mm=0.80, thick_mm=0.14,
        offsets=[(0, 0, 0), (-2.0, 0, 0), (2.0, 0, 0), (0, -0.6, 0)],
        required=True,
    )

    add_terminal_pin_cues(board, add_silk_label)

    # 4. Place visible RefDes on major chips/power/fuses/inductors/MOSFETs
    preferred_ref_pos: Dict[str, List[Tuple[float, float, float]]] = {
        "U21": [(63.6, 82.2, 90.0), (67.2, 78.6, 0.0)],
        "U25": [(59.4, 66.5, 0.0), (62.2, 71.0, 90.0)],
    }

    def ref_priority(fp: pcbnew.FOOTPRINT) -> Tuple[int, str]:
        r = fp.GetReference()
        if r.startswith("U"):
            return (0, r)
        if r.startswith(("F", "L", "Q")):
            return (1, r)
        if r in ("D1", "C1", "RT1"):
            return (2, r)
        return (3, r)

    hidden_kept: List[str] = []
    for fp in sorted(kept_refs, key=ref_priority):
        ref = fp.GetReference()
        rfield = fp.Reference()
        fbox = fab_box(fp, 0.0)
        cx = (fbox[0] + fbox[2]) / 2.0
        cy = (fbox[1] + fbox[3]) / 2.0
        w2 = (fbox[2] - fbox[0]) / 2.0
        h2 = (fbox[3] - fbox[1]) / 2.0

        rel_cands: List[Tuple[float, float, float]] = []
        if ref in preferred_ref_pos:
            for ax, ay, rot in preferred_ref_pos[ref]:
                rel_cands.append((ax - cx, ay - cy, rot))

        rel_cands.extend([
            (0.0, -(h2 + 0.9), 0.0),
            (0.0, (h2 + 0.9), 0.0),
            (-(w2 + 1.4), 0.0, 0.0),
            ((w2 + 1.4), 0.0, 0.0),
            (-(w2 + 0.9), 0.0, 90.0),
            ((w2 + 0.9), 0.0, 90.0),
        ])
        for rad in (0.7, 1.2, 1.8, 2.4, 3.0):
            for ang in range(0, 360, 30):
                ar = math.radians(ang)
                for rot_deg in (0.0, 90.0):
                    rel_cands.append(((w2 + rad) * math.cos(ar), (h2 + rad) * math.sin(ar), rot_deg))

        placed = try_place_text(
            rfield, cx, cy, rel_cands, obstacles, placed_boxes,
            owner_body=fbox, max_dist=MAX_REF_DIST_MM,
        )
        if placed is not None:
            placed_boxes.append(placed)
        else:
            rfield.SetVisible(False)
            hidden_kept.append(ref)

    add_top_oshw_badge(board, add_silk_label, obstacles, placed_boxes)
    add_bottom_oshw_badge(board)
    self_audit(board, bodies, obstacles)
    board.Save(str(PCB_PATH))
    print(
        f"Cleaned silkscreen on {PCB_PATH}: placed {len(placed_boxes)} labels/refs cleanly; "
        f"hidden crowded kept refs: {hidden_kept or 'none'}"
    )


if __name__ == "__main__":
    main()
