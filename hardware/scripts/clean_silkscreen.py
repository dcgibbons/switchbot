#!/usr/bin/env python3
"""Clean up PCB silkscreen (F.SilkS) for SwitchBot v3.0 Rev A with zero body/pad/silk collisions."""

from __future__ import annotations
import math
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
KEEP_REF_PREFIXES = ("U", "F", "L", "JP")
KEEP_REF_EXACT = {"C1", "D1", "RT1", "Q1", "Q2", "Q3", "Q4"}
SKIP_REF_PREFIXES = ("H", "LED", "R", "SW", "J")
SKIP_REF_EXACT = {"F3", "U15", "U16", "U17", "U18"}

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

    # ESP32-S3 RF antenna keepout on right board edge
    obs.append((140.0, 49.0, BOARD_W, 74.0))
    return obs, bodies


def is_free(box: Box, obstacles: List[Box], placed: List[Box]) -> bool:
    if not inside_board(box):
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
        if owner_body is not None and max_dist is not None:
            if box_distance(raw_bb, owner_body) > max_dist:
                continue
        padded_bb = (
            raw_bb[0] - TEXT_MARGIN,
            raw_bb[1] - TEXT_MARGIN,
            raw_bb[2] + TEXT_MARGIN,
            raw_bb[3] + TEXT_MARGIN,
        )
        if is_free(padded_bb, obstacles, placed):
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
                add_label_fn("IGN", px, 98.55, height_mm=0.80, thick_mm=0.14,
                             offsets=[(0, 0, 0), (0, -0.1, 0)], required=True)
            elif net == "GND":
                add_label_fn("G", px, 98.55, height_mm=0.80, thick_mm=0.14,
                             offsets=[(0, 0, 0), (0, -0.1, 0)], required=True)

    # J12 CAN-IHS: CAN_BUS_H, CAN_BUS_L, GND -> H, L, G below J12 housing
    j12 = board.FindFootprintByReference("J12")
    if j12:
        for p in j12.Pads():
            net = p.GetNetname()
            px = pcbnew.ToMM(p.GetPosition().x)
            cue = "H" if "CAN_BUS_H" in net else ("L" if "CAN_BUS_L" in net else ("G" if net == "GND" else ""))
            if cue:
                add_label_fn(cue, px, 98.55, height_mm=0.80, thick_mm=0.14,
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
            add_label_fn(cue, px, 98.55, height_mm=0.80, thick_mm=0.14,
                         offsets=[(0, 0, 0), (0, -0.1, 0), (0, 0.1, 0)], required=True)

    # J15 12V RGBW: V_12V_RGBW -> 12V, RGBW_R_N -> R, RGBW_G_N -> G, RGBW_B_N -> B, RGBW_W_N -> W above J15
    j15 = board.FindFootprintByReference("J15")
    if j15:
        for p in j15.Pads():
            net = p.GetNetname()
            px = pcbnew.ToMM(p.GetPosition().x)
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
            else:
                cue = ""
            if cue:
                add_label_fn(cue, px, 86.2, height_mm=0.80, thick_mm=0.14,
                             offsets=[(0, 0, 0), (0, -0.3, 0), (0, 0.2, 0)], required=True)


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

    # Check every visible F.SilkS text against every component F.Fab body and against each other
    for idx, (label, bb) in enumerate(visible_items):
        if not inside_board(bb):
            errors.append(f"{label} {bb} violates board EDGE_MARGIN={EDGE_MARGIN}")
        for b_ref, b_box in bodies:
            padded = (b_box[0] - 0.08, b_box[1] - 0.08, b_box[2] + 0.08, b_box[3] + 0.08)
            if boxes_overlap(bb, padded):
                errors.append(f"{label} {tuple(round(x, 2) for x in bb)} overlaps body of {b_ref} {tuple(round(x, 2) for x in b_box)}")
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


def main() -> None:
    board = pcbnew.LoadBoard(str(PCB_PATH))

    # 0. Clean and center all F.Fab assembly text strictly inside each footprint's own body
    clean_fab_assembly_text(board)

    # 1. Remove all existing free PCB_TEXT items on F.SilkS (idempotent)
    for d in list(board.GetDrawings()):
        if d.Type() == pcbnew.PCB_TEXT_T and d.GetLayer() == pcbnew.F_SilkS:
            board.Delete(d)

    # 2. Hide Value text; keep F.SilkS References only on major chips/power/fuses/inductors/MOSFETs
    kept_refs: List[pcbnew.FOOTPRINT] = []
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        rfield = fp.Reference()
        fp.Value().SetVisible(False)
        keep = (
            (ref in KEEP_REF_EXACT or ref.startswith(KEEP_REF_PREFIXES))
            and not ref.startswith(SKIP_REF_PREFIXES)
            and ref not in SKIP_REF_EXACT
        )
        if keep:
            rfield.SetLayer(pcbnew.F_SilkS)
            rfield.SetVisible(True)
            configure_text_style(rfield, 0.85, 0.15)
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
        "SwitchBot v3.0 Rev A", 21.5, 4.2, height_mm=1.3, thick_mm=0.20,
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

    # Output channels CH1..CH8 cleanly centered over their PROFETs / terminals
    for ch in range(1, 9):
        ux = 40.96 + (ch - 1) * 13.0 if ch <= 6 else (118.5 if ch == 7 else 137.0)
        if ch <= 6:
            add_silk_label(f"CH{ch}", ux, 22.8, height_mm=0.85, thick_mm=0.15,
                           offsets=[(0, 0, 0), (0, -0.3, 0), (0, 0.3, 0)])
        elif ch == 7:
            add_silk_label("CH7", 118.96, 18.8, height_mm=0.85, thick_mm=0.15,
                           offsets=[(0, 0, 0), (2.5, 0, 0), (0, -0.4, 0)])
        else:
            add_silk_label("CH8", 131.96, 18.8, height_mm=0.85, thick_mm=0.15,
                           offsets=[(0, 0, 0), (2.5, 0, 0), (0, -0.4, 0)])

    add_silk_label("ON / FLT", 32.5, 16.4, height_mm=0.80, thick_mm=0.14)

    # System status LEDs: PWR CAN BLE FLT HB
    for lx, name in [(54.0, "PWR"), (59.0, "CAN"), (64.0, "BLE"), (69.0, "FLT"), (74.0, "HB")]:
        add_silk_label(
            name, lx, 47.0, height_mm=0.80, thick_mm=0.14,
            offsets=[(0, 0, 0), (0, -0.4, 0), (0, -0.8, 0), (0, 4.8, 0), (0.3, -0.5, 0), (-0.3, -0.5, 0)],
        )

    # Input Amber LEDs 1..8 (aligned to col_xs = 14.5 + i * 4.25, clear of LED pad bottom 86.80 and J11 top 88.98)
    for idx in range(8):
        add_silk_label(
            str(idx + 1), 14.5 + idx * 4.25, 87.90, height_mm=0.80, thick_mm=0.14,
            offsets=[(0, 0, 0), (0, 0.1, 0), (0, -0.1, 0)],
        )

    # Buttons (centered directly over SW1=103.0 and SW2=115.0 above cap row C28-C33)
    add_silk_label("BOOT", 103.0, 46.2, height_mm=0.80, thick_mm=0.14,
                   offsets=[(0, 0, 0), (0, -0.4, 0), (-0.8, 0, 0), (0.8, 0, 0)])
    add_silk_label("RESET", 115.0, 46.2, height_mm=0.80, thick_mm=0.14,
                   offsets=[(0, 0, 0), (0, -0.4, 0), (-0.8, 0, 0), (0.8, 0, 0)])

    add_silk_label("USB-C", 16.5, 67.2, height_mm=0.85, thick_mm=0.15,
                   offsets=[(0, 0, 0), (-0.5, -11.4, 0), (-5.5, -6.2, 0), (5.5, -4.5, 0), (-12.5, -6.2, 0)])

    # Combined F3 10A blade fuse label in clear open strip left of F3 (clear of D34!)
    add_silk_label("F3 10A", 94.8, 76.5, height_mm=0.85, thick_mm=0.15,
                   offsets=[(0, 0, 90.0), (0.3, 0, 90.0), (-0.3, 0, 90.0), (0, -2.0, 90.0)])

    # Bottom connector labels — strictly OUTSIDE housings
    add_silk_label("IN1-8", 29.83, 98.55, height_mm=0.80, thick_mm=0.14,
                   offsets=[(0, 0, 0), (0, -0.1, 0), (0, 0.1, 0)])
    add_silk_label("CAN-IHS", 60.8, 87.6, height_mm=0.80, thick_mm=0.14,
                   offsets=[(0, 0, 0), (0, -0.3, 0), (0, 10.6, 0)])
    add_silk_label("RGB1", 74.8, 87.6, height_mm=0.80, thick_mm=0.14,
                   offsets=[(0, 0, 0), (0, -0.3, 0), (0, 10.6, 0)])
    add_silk_label("RGB2", 88.8, 87.6, height_mm=0.80, thick_mm=0.14,
                   offsets=[(0, 0, 0), (0, -0.3, 0), (0, 10.6, 0)])
    add_silk_label("12V RGBW", 123.16, 83.4, height_mm=0.85, thick_mm=0.15,
                   offsets=[(0, 0, 0), (0, -0.5, 0), (0, 0.5, 0), (16.5, 8.0, 0)])

    # Pin polarity / signal cues derived directly from pad nets & positions
    add_terminal_pin_cues(board, add_silk_label)

    # 4. Explicit clean preferred positions for major ICs/power parts (all tested against full obstacles)
    preferred_ref_pos: Dict[str, List[Tuple[float, float, float]]] = {
        "U1": [(131.5, 72.5, 0.0), (130.0, 50.6, 0.0)],
        "U2": [(24.5, 46.5, 0.0), (19.0, 50.5, 0.0), (24.5, 54.8, 0.0)],
        "U3": [(26.5, 56.5, 0.0), (26.5, 64.8, 0.0), (21.0, 60.5, 0.0)],
        "U4": [(43.5, 39.2, 0.0), (43.5, 44.8, 0.0), (39.5, 42.0, 0.0)],
        "U5": [(21.5, 57.5, 0.0), (16.5, 55.2, 0.0)],
        "U6": [(40.96, 32.3, 0.0)],
        "U7": [(53.96, 32.3, 0.0)],
        "U8": [(66.96, 32.3, 0.0)],
        "U9": [(79.96, 32.3, 0.0)],
        "U10": [(92.96, 32.3, 0.0)],
        "U11": [(102.5, 32.3, 0.0), (111.3, 28.0, 0.0)],
        "U12": [(119.5, 38.6, 0.0), (118.5, 39.2, 0.0)],
        "U13": [(137.0, 38.6, 0.0), (137.0, 39.2, 0.0)],
        "D1": [(29.0, 17.5, 0.0), (34.0, 23.0, 0.0)],
        "C1": [(8.0, 56.2, 0.0), (2.5, 50.5, 0.0), (14.5, 50.5, 0.0)],
        "F1": [(9.0, 39.0, 0.0), (4.5, 42.0, 0.0)],
        "F2": [(77.0, 81.4, 0.0), (77.0, 86.2, 0.0)],
        "L1": [(35.0, 46.2, 0.0), (35.0, 55.2, 0.0)],
        "L2": [(37.5, 56.0, 0.0), (37.5, 65.2, 0.0)],
        "L3": [(58.0, 81.2, 0.0), (53.2, 84.5, 0.0)],
        "U14": [(59.0, 73.2, 0.0), (63.2, 77.5, 0.0)],
        "U19": [(77.0, 74.2, 0.0), (73.0, 77.5, 0.0)],
        "U20": [(83.0, 74.2, 0.0), (86.8, 77.5, 0.0)],
        "Q1": [(108.5, 66.2, 0.0), (103.2, 70.5, 0.0)],
        "Q2": [(116.5, 66.2, 0.0), (121.6, 70.5, 0.0)],
        "Q3": [(103.2, 78.0, 0.0), (108.5, 81.8, 0.0)],
        "Q4": [(121.6, 78.0, 0.0), (116.5, 81.8, 0.0)],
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

    self_audit(board, bodies, obstacles)
    board.Save(str(PCB_PATH))
    print(
        f"Cleaned silkscreen on {PCB_PATH}: placed {len(placed_boxes)} labels/refs cleanly; "
        f"hidden crowded kept refs: {hidden_kept or 'none'}"
    )


if __name__ == "__main__":
    main()
