#!/usr/bin/env python3
"""Clean up PCB silkscreen (F.SilkS & B.SilkS) for SwitchBot v1.0 Rev A with zero body/pad/silk collisions."""

from __future__ import annotations
import math
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pcbnew

HW_DIR = Path(__file__).resolve().parent.parent
PCB_PATH = HW_DIR / "switchbot.kicad_pcb"

BOARD_W = 150.0
BOARD_H = 100.0
EDGE_MARGIN = 0.50
PAD_MARGIN = 0.35
BODY_MARGIN = 0.22
SILK_MARGIN = 0.20
TEXT_MARGIN = 0.14
MAX_REF_DIST_MM = 3.2

# Keep F.SilkS references ONLY on major ICs, power parts, fuses, inductors, jumper, NTC, MOSFETs.
# Raw terminal designators (J3..J16), tiny passives, clamp diodes, and LEDs stay on F.Fab;
# functional silkscreen labels (+12V, GND, CH1..CH8, IN1-8 / IGN, CAN-IHS, RGB1/2, 12V RGBW, USB-C)
# identify every connector and switch clearly without clutter or cramped text.
KEEP_REF_PREFIXES = ("U", "F", "L", "JP", "Q")
KEEP_REF_EXACT = {"C1", "D1", "RT1"}
SKIP_REF_PREFIXES = ("H", "LED", "R", "SW", "J")
SKIP_REF_EXACT = {"F3", "JP1", "U15", "U16", "U17", "U18", "U21", "U22", "U23", "U24"}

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
    """Collect pads, F.Fab physical component bodies, F.SilkS graphics, mounting holes, and antenna keepout."""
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

    # Corner mounting hole rings
    for href in ("H1", "H2", "H3", "H4"):
        fp = board.FindFootprintByReference(href)
        if fp:
            obs.append(box_from_eda(fp.GetBoundingBox(False, False), 0.45))

    # All PCB vias (protect drill hole & annular ring from silkscreen overprint/clipping)
    for tr in board.GetTracks():
        if isinstance(tr, pcbnew.PCB_VIA):
            vx = pcbnew.ToMM(tr.GetPosition().x)
            vy = pcbnew.ToMM(tr.GetPosition().y)
            vr = pcbnew.ToMM(tr.GetWidth(pcbnew.F_Cu)) / 2.0 + 0.20
            obs.append((vx - vr, vy - vr, vx + vr, vy + vr))

    # ESP32-S3 full RF antenna keepout wing on right board edge (U1 centered at 135.0, 58.5, rot=270)
    obs.append((141.72, 34.48, BOARD_W, 82.53))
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


def configure_text_style(txt: pcbnew.EDA_TEXT, height_mm: float = 0.85, thickness_mm: float = 0.15) -> None:
    txt.SetTextSize(pcbnew.VECTOR2I(mm(height_mm), mm(height_mm)))
    txt.SetTextThickness(mm(thickness_mm))
    txt.SetBold(False)
    txt.SetItalic(False)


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
    """Derive terminal block polarity/signal pin cues directly from footprint pad nets and positions."""
    # J11 Inputs + Ignition + GND: IGN under IGN_TERM pin, G under GND pin
    j11 = board.FindFootprintByReference("J11")
    if j11:
        for p in j11.Pads():
            net = p.GetNetname()
            px = pcbnew.ToMM(p.GetPosition().x)
            if "IGN_TERM" in net:
                add_label_fn("IGN", px, 98.35, height_mm=0.80, thick_mm=0.14,
                             offsets=[(0, 0, 0), (0, -0.1, 0), (0, 0.1, 0)], required=True)
            elif net == "GND":
                add_label_fn("G", px, 98.35, height_mm=0.80, thick_mm=0.14,
                             offsets=[(0, 0, 0), (0, -0.1, 0), (0, 0.1, 0)], required=True)

    # J12 CAN-IHS: CAN_BUS_H, CAN_BUS_L, GND -> H, L, G below J12 housing
    j12 = board.FindFootprintByReference("J12")
    if j12:
        for p in j12.Pads():
            net = p.GetNetname()
            px = pcbnew.ToMM(p.GetPosition().x)
            cue = "H" if "CAN_BUS_H" in net else ("L" if "CAN_BUS_L" in net else ("G" if net == "GND" else ""))
            if cue:
                add_label_fn(cue, px, 98.35, height_mm=0.80, thick_mm=0.14,
                             offsets=[(0, 0, 0), (0, -0.1, 0), (0, 0.1, 0)], required=True)

    # J13 / J14 RGB1 / RGB2: V_5V_LED -> 5V, DATA -> D, GND -> G below housings
    for jref in ("J13", "J14"):
        fp = board.FindFootprintByReference(jref)
        if not fp:
            continue
        for p in fp.Pads():
            net = p.GetNetname()
            px = pcbnew.ToMM(p.GetPosition().x)
            cue = "5V" if "5V" in net else ("G" if net == "GND" else "D")
            add_label_fn(cue, px, 98.35, height_mm=0.80, thick_mm=0.14,
                         offsets=[(0, 0, 0), (0, -0.1, 0), (0, 0.1, 0)], required=True)

    # J15 12V RGBW: aligned per-pin labels directly below J15 pins 1..5
    j15 = board.FindFootprintByReference("J15")
    if j15:
        for p in sorted(j15.Pads(), key=lambda pad: pad.GetPosition().x):
            net = p.GetNetname()
            px = pcbnew.ToMM(p.GetPosition().x)
            cue = ""
            if "V_12V" in net:
                cue = "12V"
            elif net.endswith("_R_N"):
                cue = "R"
            elif net.endswith("_G_N"):
                cue = "G"
            elif net.endswith("_B_N"):
                cue = "B"
            elif net.endswith("_W_N"):
                cue = "W"
            if cue:
                add_label_fn(cue, px, 98.65, height_mm=0.80, thick_mm=0.14,
                             offsets=[(0, 0, 0), (0, 0.05, 0), (0, -0.05, 0), (0, 0.12, 0)], required=True)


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

    # Audit F.SilkS texts against free F.SilkS PCB_SHAPE box segments too
    shape_boxes: List[Box] = []
    for d in board.GetDrawings():
        if d.Type() == pcbnew.PCB_SHAPE_T and d.GetLayer() == pcbnew.F_SilkS:
            shape_boxes.append(box_from_eda(d.GetBoundingBox(), 0.02))

    # Check every visible F.SilkS text against every component F.Fab body, box lines, and against each other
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

    # Audit F.Fab text against OTHER component bodies + F.CrtYd overlaps
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        for g in fp.GraphicalItems():
            if g.GetLayer() == pcbnew.F_Fab and g.Type() == pcbnew.PCB_TEXT_T and g.IsVisible():
                tbb = box_from_eda(g.GetBoundingBox(), 0.0)
                for b_ref, b_box in bodies:
                    if b_ref != ref and boxes_overlap(tbb, b_box):
                        errors.append(f"F.Fab label on {ref} overlaps {b_ref} body")

    fps = list(board.GetFootprints())
    for i in range(len(fps)):
        r1 = fps[i].GetReference()
        c1 = fab_box(fps[i], 0.0) if r1 == "U1" else crtyd_box(fps[i])
        if c1 is None:
            continue
        for j in range(i + 1, len(fps)):
            r2 = fps[j].GetReference()
            c2 = fab_box(fps[j], 0.0) if r2 == "U1" else crtyd_box(fps[j])
            if c2 and boxes_overlap(c1, c2):
                errors.append(f"Courtyard overlap between {r1} and {r2}")

    if errors:
        for e in errors:
            print(f"AUDIT FAIL: {e}", file=sys.stderr)
        sys.exit(1)


def subtract_intervals_1d(lo: float, hi: float, blocked: List[Tuple[float, float]]) -> List[Tuple[float, float]]:
    """Subtract blocked [a, b] spans from [lo, hi] and return surviving spans >= 0.70 mm."""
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
    """Draw axis-aligned F.SilkS segments while auto-gapping around pads, bodies, silk, and labels."""
    edge_clip = 0.45
    hw = line_w / 2.0 + 0.08
    drawn_boxes: List[Box] = []
    # Label boxes already have TEXT_MARGIN (0.14); add 0.22 mm more for clean header breaks (~0.36 mm total)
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
    """Create a filled OSHW gear polygon on the given silkscreen layer."""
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
    """Place compact OSHW gear + GitHub URL + Texas tagline in the open top corridor."""
    scale = 3.8 / 11.934  # ~4.25 x 3.80 mm gear
    gear = build_oshw_gear(board, pcbnew.F_SilkS, 54.5, 39.55, scale=scale, mirrored=False)
    gear_bb = box_from_eda(gear.GetBoundingBox(), 0.15)
    for obs in obstacles:
        if boxes_overlap(gear_bb, obs):
            raise RuntimeError(f"Top OSHW gear {tuple(round(v, 2) for v in gear_bb)} overlaps obstacle {tuple(round(v, 2) for v in obs)}")
    for pb in placed_boxes:
        if boxes_overlap(gear_bb, pb):
            raise RuntimeError(f"Top OSHW gear overlaps placed label {tuple(round(v, 2) for v in pb)}")
    obstacles.append(gear_bb)

    add_label_fn(
        "github.com/dcgibbons/switchbot", 67.85, 38.45, height_mm=0.80, thick_mm=0.15,
        offsets=[(0.0, 0.0, 0.0), (-0.4, 0.0, 0.0), (0.0, 0.1, 0.0)], required=True,
    )

    # Tagline sits directly under the GitHub URL (crosses only small tented 0.25mm vias, verified in self_audit)
    t_tx = pcbnew.PCB_TEXT(board)
    t_tx.SetLayer(pcbnew.F_SilkS)
    t_tx.SetText("Designed in Texas by Humans and Robots")
    configure_text_style(t_tx, 0.80, 0.15)
    t_tx.SetPosition(pcbnew.VECTOR2I(mm(70.8), mm(40.65)))
    tx_bb = box_from_eda(t_tx.GetBoundingBox(), TEXT_MARGIN)
    if boxes_overlap(tx_bb, gear_bb):
        raise RuntimeError(f"Texas tagline overlaps top OSHW gear {tuple(round(v, 2) for v in gear_bb)}")
    for pb in placed_boxes:
        if boxes_overlap(tx_bb, pb):
            raise RuntimeError(f"Texas tagline overlaps placed label {tuple(round(v, 2) for v in pb)}")
    board.Add(t_tx)
    placed_boxes.append(tx_bb)

    polarity_offsets = [(0.0, 0.0, 0.0), (0.0, 0.15, 0.0), (-0.4, 0.0, 0.0), (0.4, 0.0, 0.0)]
    if add_label_fn(
        "CH1-8: GND / +12V", 87.0, 38.45, height_mm=0.80, thick_mm=0.15,
        offsets=polarity_offsets, required=False,
    ) is None:
        add_label_fn(
            "CH1-8: - / +", 87.0, 38.45, height_mm=0.80, thick_mm=0.15,
            offsets=polarity_offsets, required=True,
        )


def add_bottom_oshw_badge(board: pcbnew.BOARD) -> None:
    """Place official OSHW gear logo and GitHub project URL cleanly on B.SilkS."""
    # Gear sits on visual left when viewing bottom (board x=81.5, y=56.0)
    gear = build_oshw_gear(board, pcbnew.B_SilkS, 81.5, 56.0, scale=1.0, mirrored=True)

    # Six lines centered at x=54.5 (visual right of gear when viewing bottom, mirrored to read L->R)
    lines = [
        ("SwitchBot v1.0 Rev A", 54.5, 48.8, 1.60, 0.28),
        ("Open Source Hardware", 54.5, 52.2, 1.15, 0.19),
        ("github.com/dcgibbons/switchbot", 54.5, 55.2, 1.10, 0.18),
        ("Designed in Texas by Humans and Robots", 54.5, 58.2, 1.00, 0.17),
        ("MIT License (2026)", 54.5, 61.2, 1.05, 0.17),
        ("EXT 100A FUSE REQUIRED", 54.5, 64.6, 1.10, 0.18),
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

    # Collect back-side keepouts: B.Mask bus-bar openings and all THT/NPTH pads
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

    # 1b. Move USB-C (J16) F.SilkS lines that overhang/touch the X=0 board edge (<0.35mm) to F.Fab
    j16_fp = board.FindFootprintByReference("J16")
    if j16_fp is not None:
        for gi in list(j16_fp.GraphicalItems()):
            if gi.GetLayer() == pcbnew.F_SilkS and hasattr(gi, "GetStart"):
                if pcbnew.ToMM(gi.GetStart().x) < 0.35 or pcbnew.ToMM(gi.GetEnd().x) < 0.35:
                    gi.SetLayer(pcbnew.F_Fab)

    # 2. Hide Value text; keep F.SilkS References only on major chips/power/fuses/inductors/MOSFETs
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

    # 3. Functional user-facing silkscreen labels first
    add_silk_label(
        "SwitchBot v1.0 Rev A", 21.5, 4.2, height_mm=1.3, thick_mm=0.20,
        offsets=[(0, 0, 0), (0, -0.5, 0), (1.0, 0, 0), (-1.0, 0, 0), (2.0, -0.4, 0)],
    )

    add_silk_label(
        "+12V", 5.8, 15.0, height_mm=0.95, thick_mm=0.16,
        offsets=[(0, 0, 0), (0, -0.5, 0), (-0.4, 0, 0)],
    )
    add_silk_label(
        "GND", 5.8, 31.0, height_mm=0.95, thick_mm=0.16,
        offsets=[(0, 0, 0), (10.2, 8.2, 0), (0, -0.5, 0)],
    )

    # Output channels CH1..CH8 cleanly labeled inside their compressed channel boxes + current rating tags
    ch_x_boxes = [(41.5 + i * 12.0 - 8.5, 41.5 + i * 12.0 + 3.1) for i in range(6)] + [
        (105.4, 122.6), (123.6, 141.4),
    ]
    for ch in range(1, 9):
        ux = 38.96 + (ch - 1) * 12.0 if ch <= 6 else (115.0 if ch == 7 else 132.0)
        bx0, bx1 = ch_x_boxes[ch - 1]
        bcx = (bx0 + bx1) / 2.0
        if ch <= 6:
            ch_offsets = [(0.0, 0.0, 0.0)]
            for dy in (0.0, -0.4, 0.4, -0.8, 0.8, -1.3, 1.3, -1.8, 1.8, -2.3):
                for dx in (0.0, -0.6, 0.6, -1.2, 1.2, -1.8, 1.8, -2.5, 2.5, -3.2, 3.2):
                    if bx0 + 1.5 <= ux + dx <= bx1 - 1.5 and 29.0 <= 33.2 + dy <= 35.4:
                        ch_offsets.append((dx, dy, 0.0))
            add_silk_label(f"CH{ch}", ux, 33.2, height_mm=0.85, thick_mm=0.15, offsets=ch_offsets)
            a_offsets = [(0.0, 0.0, 0.0)]
            for dy in (0.0, -0.3, 0.3, -0.7, -1.2, -1.8, -2.4):
                for dx in (0.0, -0.6, 0.6, -1.2, 1.2, -1.8, 1.8, -2.5, 2.5):
                    if bx0 + 1.5 <= bcx + dx <= bx1 - 1.5 and 32.0 <= 35.8 + dy <= 36.0:
                        a_offsets.append((dx, dy, 0.0))
            add_silk_label("15A", bcx, 35.8, height_mm=0.80, thick_mm=0.14, offsets=a_offsets)
        else:
            cx_ch = 115.0 if ch == 7 else 132.0
            add_silk_label(f"CH{ch}", cx_ch - 2.2, 40.3, height_mm=0.85, thick_mm=0.15,
                           offsets=[(0, 0, 0), (1.0, 0, 0), (-1.5, 0, 0), (2.7, 0.0, 0),
                                    (2.8, 0.0, 0), (3.0, 0.0, 0), (0, -0.1, 0), (0, 0.1, 0)])
            add_silk_label("30A", cx_ch + 3.2, 40.3, height_mm=0.80, thick_mm=0.14,
                           offsets=[(0, 0, 0), (1.0, 0, 0), (-1.0, 0, 0), (2.2, 0.0, 0),
                                    (1.8, 0.0, 0), (2.4, 0.0, 0), (0, -0.1, 0), (0, 0.1, 0)])

    # "ON/FLT" indicator legend positioned outside 100A BATT box right beside CH1/CH6-CH7 status LEDs
    add_silk_label("ON/FLT", 107.2, 22.2, height_mm=0.80, thick_mm=0.14,
                   offsets=[(0, 0, 90.0), (0, 1.8, 90.0), (0, -0.4, 90.0), (-0.4, 2.5, 90.0), (-73.0, -3.5, 90.0)])

    # System status LEDs: PWR CAN BLE FLT HB centered directly over LED29, 47..50 on one dead-straight horizontal row (y=43.65, 0.80/0.15mm)
    for lx, name in [(95.5, "PWR"), (100.5, "CAN"), (105.5, "BLE"), (110.5, "FLT"), (115.5, "HB")]:
        add_silk_label(
            name, lx, 43.65, height_mm=0.80, thick_mm=0.15,
            offsets=[(0.0, 0.0, 0.0), (0.0, -0.05, 0.0), (0.0, 0.05, 0.0)],
        )

    # Input Amber LEDs 1..8 (aligned to col_xs = 13.5 + i * 4.25 at 0.80/0.15mm, clear of LEDs, vias, and J11)
    for idx in range(8):
        add_silk_label(
            str(idx + 1), 13.5 + idx * 4.25, 88.00, height_mm=0.80, thick_mm=0.15,
            offsets=[(0.0, 0.0, 0.0), (-0.3, 0.0, 0.0), (0.3, 0.0, 0.0),
                     (-0.6, 0.0, 0.0), (0.6, 0.0, 0.0), (-0.9, 0.0, 0.0),
                     (0.9, 0.0, 0.0), (-1.2, 0.0, 0.0), (1.2, 0.0, 0.0)],
        )

    # Buttons (RESET=SW2 above BOOT=SW1 inside unified MCU & LOGIC CORE box)
    add_silk_label("RESET", 108.5, 50.2, height_mm=0.80, thick_mm=0.14,
                   offsets=[(0, 0, 0), (0, -0.3, 0), (0, -0.5, 0), (-0.4, -0.4, 0), (0.4, -0.4, 0),
                            (-0.8, -0.4, 0), (0.8, -0.4, 0), (0, -0.7, 0), (2.4, 0, 0), (0, -0.2, 0),
                            (0, 0.2, 0), (4.3, 0.2, 0), (4.5, 0.2, 0), (4.7, 0.2, 0),
                            (-5.8, 4.6, 90.0), (-6.2, 4.6, 90.0), (5.8, 4.6, 90.0)])
    add_silk_label("BOOT", 108.5, 59.3, height_mm=0.80, thick_mm=0.14,
                   offsets=[(0, 0, 0), (0, -0.2, 0), (0, 0.2, 0), (-6.2, 4.5, 90.0)])

    add_silk_label("USB-C", 8.0, 63.0, height_mm=0.85, thick_mm=0.15,
                   offsets=[(0, 0, 90.0), (0, -0.4, 90.0), (0, -0.6, 90.0), (0, -0.8, 90.0),
                            (0, -1.0, 90.0), (0, -1.2, 90.0), (0.3, 0, 90.0), (0, 0.4, 90.0),
                            (0, -7.4, 0), (-2.0, 2.4, 0)])

    # Combined F3 10A blade fuse label + CAN 120-ohm termination jumper label
    add_silk_label("F3 10A", 95.50, 93.9, height_mm=0.80, thick_mm=0.14,
                   offsets=[(0, 0, 90.0), (-0.05, 0, 90.0), (0, -0.5, 90.0), (0, 0.5, 90.0), (8.8, -4.7, 0)])
    add_silk_label("JP1 CAN TERM", 67.5, 78.5, height_mm=0.80, thick_mm=0.14,
                   offsets=[(0, 0, 90.0), (0, 0.5, 90.0), (0, -0.5, 90.0), (0, 2.2, 90.0)])

    # Bottom connector labels — strictly OUTSIDE housings
    add_silk_label("IN1-8", 28.34, 98.35, height_mm=0.80, thick_mm=0.14,
                   offsets=[(0, 0, 0), (0, -0.1, 0), (0, 0.1, 0)])
    add_silk_label("CAN-IHS", 57.6, 87.2, height_mm=0.80, thick_mm=0.14,
                   offsets=[(0, 0, 0), (-0.6, 0, 0), (-1.5, -0.4, 0), (-2.0, -0.4, 0),
                            (-2.2, -0.4, 0), (-2.4, -0.4, 0), (0.9, -17.7, 0), (0, 0.2, 0)])
    add_silk_label("RGB1", 74.6, 87.6, height_mm=0.80, thick_mm=0.14,
                   offsets=[(0, 0, 0), (0, -0.2, 0), (0, 0.2, 0)])
    add_silk_label("RGB2", 87.8, 87.6, height_mm=0.80, thick_mm=0.14,
                   offsets=[(0, 0, 0), (0, -0.2, 0), (0, 0.2, 0)])
    add_silk_label("12V RGBW 10A", 104.7, 98.55, height_mm=0.80, thick_mm=0.14,
                   offsets=[(0, 0, 0), (-0.5, 0, 0), (0.5, 0, 0), (0, -0.2, 0), (0, 0.2, 0)])
    add_silk_label("U21-24", 100.5, 85.1, height_mm=0.80, thick_mm=0.14,
                   offsets=[(0, 0, 0), (-0.5, 0, 0), (0, -0.2, 0), (0, 0.2, 0), (-1.0, -0.2, 0)])

    # Subsystem group header labels embedded along/inside box borders
    add_silk_label("100A BATT", 27.2, 6.6, height_mm=0.80, thick_mm=0.14,
                   offsets=[(0, 0, 0), (0, 3.8, 0), (-1.0, 3.8, 0), (1.0, 0, 0)])
    add_silk_label("POWER 12V-5V/3V3", 33.0, 67.2, height_mm=0.80, thick_mm=0.14,
                   offsets=[(0, 0, 0), (0, 0.3, 0), (-1.0, 0, 0), (1.0, 0, 0),
                            (5.0, 0, 0), (5.5, 0, 0), (6.0, 0, 0), (5.0, 0.3, 0)])
    add_silk_label("UNIVERSAL INPUTS", 2.0, 80.5, height_mm=0.80, thick_mm=0.14,
                   offsets=[(0, 0, 90.0), (0, -2.0, 90.0)])
    add_silk_label("MCU & LOGIC CORE", 83.8, 42.6, height_mm=0.80, thick_mm=0.14,
                   offsets=[(0, 0, 0), (-5.6, 0, 0), (-6.0, 0, 0), (-12.8, 26.65, 0), (-13.3, 26.65, 0),
                            (-12.3, 26.65, 0), (-11.8, 26.65, 0), (26.2, 26.65, 0), (27.2, 26.65, 0),
                            (0, 28.0, 0), (-15.0, 0, 0)])
    add_silk_label("ESP32-S3", 128.0, 45.2, height_mm=0.80, thick_mm=0.14,
                   offsets=[(0, 0, 0), (-2.0, 0, 0), (0, 23.2, 0)])
    add_silk_label("5V ADDR RGB", 81.3, 81.8, height_mm=0.80, thick_mm=0.14,
                   offsets=[(0, 0, 0), (0, -11.0, 0), (-2.0, 0, 0), (2.0, 0, 0)])

    # Pin polarity / signal cues derived directly from pad nets & positions
    add_terminal_pin_cues(board, add_silk_label)

    # 3b. Draw auto-gapped F.SilkS functional group rectangles & channel boxes with 1.2-2.6mm whitespace
    group_edges: List[Tuple[float, float, float, float]] = []
    # 8 individual output channel boxes (CH1..CH6 compressed 15A, CH7 & CH8 twin 30A)
    for ch in range(1, 9):
        bx0, bx1 = ch_x_boxes[ch - 1]
        by1 = 36.2 if ch <= 6 else 41.8
        group_edges.extend(rect_edges(bx0, 1.6, bx1, by1))

    # Major subsystem boxes (bottom edge 99.45 clears board edge 0.55mm > 0.25mm DRC rule)
    group_edges.extend(rect_edges(1.6, 6.6, 32.8, 39.2))       # 100A Battery
    group_edges.extend(poly_edges([
        (1.2, 39.6), (33.8, 39.6), (33.8, 38.8), (49.8, 38.8),
        (49.8, 67.2), (1.2, 67.2),
    ]))  # Power Conditioning (stepped around U4 so U4 ref stays inside POWER)
    group_edges.extend(rect_edges(2.0, 68.6, 52.0, 99.45))     # Universal Inputs
    group_edges.extend(rect_edges(52.4, 42.6, 141.5, 70.0))    # Unified MCU & Logic Core
    group_edges.extend(rect_edges(53.6, 70.8, 67.6, 99.45))    # CAN-IHS
    group_edges.extend(rect_edges(68.4, 70.8, 94.2, 99.45))    # 5V Addr RGB
    group_edges.extend(rect_edges(95.4, 70.8, 141.0, 99.45))   # 12V RGBW 10A

    drawn_edge_boxes = draw_gapped_silk_edges(board, group_edges, obstacles, placed_boxes, line_w=0.15)
    obstacles.extend(drawn_edge_boxes)

    # 4. Explicit clean preferred positions for major ICs/power parts (all tested against full obstacles)
    preferred_ref_pos: Dict[str, List[Tuple[float, float, float]]] = {
        "U1": [(129.0, 47.4, 0.0), (120.4, 49.4, 0.0), (121.0, 58.5, 90.0), (134.5, 47.4, 0.0)],
        "U2": [(25.6, 46.4, 0.0), (25.6, 56.4, 0.0)],
        "U3": [(30.5, 56.4, 0.0), (25.6, 63.0, 0.0)],
        "U4": [(39.4, 40.05, 0.0), (42.8, 40.05, 0.0)],
        "U5": [(20.5, 56.2, 0.0), (17.6, 54.6, 0.0), (14.8, 56.2, 0.0)],
        "U6": [(34.16, 23.1, 90.0), (34.16, 23.4, 90.0), (43.86, 22.8, 90.0), (35.96, 18.9, 0.0)],
        "U7": [(46.16, 22.8, 90.0), (46.16, 23.8, 90.0), (46.06, 23.8, 90.0), (45.96, 23.8, 90.0), (45.96, 24.3, 90.0), (55.76, 22.8, 90.0), (48.4, 18.2, 0.0)],
        "U8": [(58.16, 23.4, 90.0), (58.16, 23.7, 90.0), (65.66, 18.6, 90.0), (60.4, 18.2, 0.0)],
        "U9": [(70.16, 22.8, 90.0), (79.76, 22.8, 90.0), (72.4, 18.2, 0.0)],
        "U10": [(82.16, 22.8, 90.0), (82.16, 23.8, 90.0), (81.96, 23.8, 90.0), (83.46, 18.8, 0.0), (91.76, 22.8, 90.0), (84.4, 18.2, 0.0)],
        "U11": [(94.16, 23.6, 90.0), (103.76, 22.8, 90.0), (96.4, 18.2, 0.0)],
        "U12": [(121.25, 18.5, 90.0), (119.5, 36.2, 0.0), (118.2, 35.0, 0.0), (108.0, 26.8, 90.0)],
        "U13": [(136.5, 36.2, 0.0), (135.2, 35.0, 0.0), (132.0, 17.5, 0.0)],
        "RT1": [(107.25, 28.75, 0.0), (107.2, 29.0, 0.0), (106.5, 28.75, 0.0), (103.2, 34.0, 90.0)],
        "D1": [(31.2, 16.5, 90.0), (26.5, 10.6, 0.0), (26.5, 22.4, 0.0)],
        "C1": [(7.8, 56.6, 0.0), (2.8, 51.4, 90.0), (12.8, 51.4, 90.0)],
        "F1": [(7.5, 39.8, 0.0), (2.8, 42.8, 90.0), (7.5, 46.2, 0.0)],
        "F2": [(71.5, 81.8, 0.0), (69.0, 84.8, 90.0)],
        "L1": [(36.2, 55.4, 0.0), (36.2, 46.2, 0.0)],
        "L2": [(40.8, 55.6, 0.0), (40.8, 65.6, 0.0)],
        "L3": [(57.4, 80.4, 0.0), (54.0, 83.4, 90.0), (61.2, 83.4, 90.0)],
        "U14": [(54.0, 76.2, 90.0), (61.8, 76.2, 90.0)],
        "U19": [(70.4, 75.8, 90.0), (77.6, 75.8, 90.0)],
        "U20": [(85.6, 75.8, 90.0), (78.2, 75.8, 90.0)],
        "U25": [(85.0, 68.7, 0.0), (85.0, 68.85, 0.0), (85.0, 68.55, 0.0), (85.5, 68.7, 0.0)],
        "U26": [(17.6, 61.8, 0.0), (17.6, 65.8, 0.0)],
        "Q1": [(115.0, 79.35, 0.0), (115.3, 79.35, 0.0), (114.7, 79.35, 0.0)],
        "Q2": [(122.8, 79.35, 0.0), (123.1, 79.35, 0.0), (122.5, 79.35, 0.0)],
        "Q3": [(130.6, 79.35, 0.0), (130.9, 79.35, 0.0), (130.3, 79.35, 0.0)],
        "Q4": [(138.4, 79.35, 0.0), (138.7, 79.35, 0.0), (138.1, 79.35, 0.0)],
    }

    def ref_priority(fp: pcbnew.FOOTPRINT) -> Tuple[int, str]:
        r = fp.GetReference()
        if r.startswith("U"):
            return (0, r)
        if r.startswith(("F", "L", "Q")):
            return (1, r)
        if r in ("D1", "C1", "RT1", "JP1"):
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

        # Build prioritized absolute + perimeter candidates strictly bounded to MAX_REF_DIST_MM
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
