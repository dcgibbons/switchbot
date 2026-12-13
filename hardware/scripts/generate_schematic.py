#!/usr/bin/env python3
"""Generate the complete 6-sheet KiCad 9 hierarchical schematic for SwitchBot v1.0 Rev C."""

from __future__ import annotations
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from kicad_utils import (
    SymbolLibraryCache,
    det_uuid,
    format_sexpr,
    get_symbol_pins,
    pin_sheet_pos,
    quote,
    unquote,
)

HW_DIR = Path(__file__).resolve().parent.parent
CUSTOM_LIB = HW_DIR / "lib" / "switchbot.kicad_sym"
ROOT_UUID = "a1000000-0000-4000-8000-000000000001"

SHEETS = [
    ("Power Supply & USB-C", "power.kicad_sch", "a1000000-0000-4000-8000-000000000002", "2"),
    ("MCU & Input MUX", "mcu_and_io.kicad_sch", "a1000000-0000-4000-8000-000000000003", "3"),
    ("10-CH Low-Side Outputs", "outputs_lowside.kicad_sch", "a1000000-0000-4000-8000-000000000004", "4"),
    ("Universal Inputs & Wake", "inputs_universal.kicad_sch", "a1000000-0000-4000-8000-000000000005", "5"),
    ("CAN-IHS & RGB Data", "can_and_rgb.kicad_sch", "a1000000-0000-4000-8000-000000000006", "6"),
]

# Verified KiCad 9 Footprints (Rev C Compact Automotive-Hardened RTMR Controller)
FP_R0603 = "Resistor_SMD:R_0603_1608Metric"
FP_R0805 = "Resistor_SMD:R_0805_2012Metric"
FP_R1206 = "Resistor_SMD:R_1206_3216Metric"
FP_C0603 = "Capacitor_SMD:C_0603_1608Metric"
FP_C0805 = "Capacitor_SMD:C_0805_2012Metric"
FP_C1206 = "Capacitor_SMD:C_1206_3216Metric"
FP_LED0805 = "LED_SMD:LED_0805_2012Metric"
FP_SMA = "Diode_SMD:D_SMA"
FP_SMC = "Diode_SMD:D_SMC"
FP_SOD123 = "Diode_SMD:D_SOD-123"
FP_SOT23 = "Package_TO_SOT_SMD:SOT-23"
FP_SOT23_5 = "Package_TO_SOT_SMD:SOT-23-5"
FP_SOT23_6 = "Package_TO_SOT_SMD:SOT-23-6"
FP_SOT223 = "Package_TO_SOT_SMD:SOT-223-3_TabPin2"
FP_SC70_5 = "Package_TO_SOT_SMD:SOT-353_SC-70-5"
FP_FUSE2920 = "Fuse:Fuse_2920_7451Metric"
FP_L_5V = "Inductor_SMD:L_Sunlord_SWPA6045S"
FP_L_3V3 = "Inductor_SMD:L_Sunlord_SWPA4018S"
FP_L_CMC = "switchbot:L_TDK_ACT45B_1812_Horizontal"
FP_USBC = "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12"
FP_SW_TS = "Button_Switch_SMD:SW_Push_1P1T_XKB_TS-1187A"
FP_MF_2X1 = "Connector_Molex:Molex_Micro-Fit_3.0_43045-0221_2x01-1MP_P3.00mm_Horizontal"
FP_MF_2X2 = "Connector_Molex:Molex_Micro-Fit_3.0_43045-0421_2x02-1MP_P3.00mm_Horizontal"
FP_MF_2X3 = "Connector_Molex:Molex_Micro-Fit_3.0_43045-0621_2x03-1MP_P3.00mm_Horizontal"
FP_MF_2X4 = "Connector_Molex:Molex_Micro-Fit_3.0_43045-0821_2x04-1MP_P3.00mm_Horizontal"
FP_MF_2X5 = "Connector_Molex:Molex_Micro-Fit_3.0_43045-1021_2x05-1MP_P3.00mm_Horizontal"
FP_MF_2X6 = "Connector_Molex:Molex_Micro-Fit_3.0_43045-1221_2x06-1MP_P3.00mm_Horizontal"
FP_SOD323 = "Diode_SMD:D_SOD-323"
FP_SMB = "Diode_SMD:D_SMB"
FP_SOIC14 = "Package_SO:SOIC-14_3.9x8.7mm_P1.27mm"
FP_SOIC16 = "Package_SO:SOIC-16_3.9x9.9mm_P1.27mm"


class GlobalCounter:
    def __init__(self):
        # Start auto-counters strictly above explicitly reserved designators
        self.counts: Dict[str, int] = {
            "D": 55,
            "C": 30,
            "R": 30,
            "LED": 30,
            "U": 25,
            "Q": 10,
            "J": 20,
            "F": 5,
            "L": 5,
            "SW": 2,
            "JP": 1,
        }
        self.used_refs: Set[str] = set()

    def next(self, prefix: str) -> str:
        n = self.counts.get(prefix, 0) + 1
        self.counts[prefix] = n
        if prefix == "#PWR":
            return f"#PWR{n:03d}"
        if prefix == "#FLG":
            return f"#FLG{n:03d}"
        ref = f"{prefix}{n}"
        while ref in self.used_refs:
            n += 1
            self.counts[prefix] = n
            ref = f"{prefix}{n}"
        return ref

    def claim(self, ref: str) -> None:
        if ref in self.used_refs:
            raise ValueError(f"Duplicate reference designator: {ref}")
        self.used_refs.add(ref)


class PlacedSym:
    def __init__(self, ref: str, x: float, y: float, rot: int, pins: Dict[str, dict]):
        self.ref = ref
        self.x = x
        self.y = y
        self.rot = rot
        self.pins = pins

    def pin(self, pnum: str) -> Tuple[float, float]:
        p = self.pins[str(pnum)]
        return pin_sheet_pos(self.x, self.y, self.rot, p["x"], p["y"])


class SheetBuilder:
    def __init__(
        self,
        cache: SymbolLibraryCache,
        counter: GlobalCounter,
        filename: str,
        sheet_uuid: str,
        page_num: str,
        title: str,
        paper: str = "A3",
        is_root: bool = False,
    ):
        self.cache = cache
        self.counter = counter
        self.filename = filename
        self.sheet_uuid = sheet_uuid
        self.page_num = page_num
        self.title = title
        self.paper = paper
        self.is_root = is_root
        self.inst_path = f"/{ROOT_UUID}" if is_root else f"/{ROOT_UUID}/{sheet_uuid}"
        self.lib_symbols: Dict[str, List] = {}
        self.pin_cache: Dict[str, Dict[str, dict]] = {}
        self.elements: List[List] = []
        self.wires: List[Tuple[float, float, float, float]] = []
        self.junctions: Set[Tuple[float, float]] = set()
        self.conn_points: Set[Tuple[float, float]] = set()
        self._seq = 0

    def _uid(self, tag: str) -> str:
        self._seq += 1
        return quote(det_uuid(f"{self.filename}:{tag}:{self._seq}"))

    def ensure_lib_sym(self, lib_name: str, sym_name: str) -> str:
        full_id = f"{lib_name}:{sym_name}"
        if full_id not in self.lib_symbols:
            sym = self.cache.get_flattened_symbol(lib_name, sym_name, full_id=full_id)
            self.lib_symbols[full_id] = sym
            self.pin_cache[full_id] = get_symbol_pins(sym)
        return full_id

    def add_text(self, text: str, x: float, y: float, size: float = 2.0, bold: bool = True) -> None:
        font = ["font", ["size", str(size), str(size)]]
        if bold:
            font.append(["bold", "yes"])
        self.elements.append([
            "text",
            quote(text),
            ["exclude_from_sim", "no"],
            ["at", str(round(x, 2)), str(round(y, 2)), "0"],
            ["effects", font, ["justify", "left", "top"]],
            ["uuid", self._uid("txt")],
        ])

    def add_wire(self, x1: float, y1: float, x2: float, y2: float) -> None:
        x1, y1, x2, y2 = round(x1, 2), round(y1, 2), round(x2, 2), round(y2, 2)
        if x1 == x2 and y1 == y2:
            return
        self.wires.append((x1, y1, x2, y2))
        self.conn_points.add((x1, y1))
        self.conn_points.add((x2, y2))

    def add_ortho(self, x1: float, y1: float, x2: float, y2: float, h_first: bool = True) -> None:
        x1, y1, x2, y2 = round(x1, 2), round(y1, 2), round(x2, 2), round(y2, 2)
        if x1 == x2 or y1 == y2:
            self.add_wire(x1, y1, x2, y2)
        elif h_first:
            self.add_wire(x1, y1, x2, y1)
            self.add_wire(x2, y1, x2, y2)
        else:
            self.add_wire(x1, y1, x1, y2)
            self.add_wire(x1, y2, x2, y2)

    def add_junction(self, x: float, y: float) -> None:
        pt = (round(x, 2), round(y, 2))
        self.junctions.add(pt)
        self.conn_points.add(pt)

    def add_nc(self, x: float, y: float) -> None:
        self.elements.append([
            "no_connect",
            ["at", str(round(x, 2)), str(round(y, 2))],
            ["uuid", self._uid("nc")],
        ])

    def add_label(self, name: str, x: float, y: float, rot: int = 0, justify: str = "left") -> None:
        pt = (round(x, 2), round(y, 2))
        self.conn_points.add(pt)
        self.elements.append([
            "label",
            quote(name),
            ["at", str(pt[0]), str(pt[1]), str(rot)],
            ["fields_autoplaced", "yes"],
            ["effects", ["font", ["size", "1.27", "1.27"]], ["justify", justify, "bottom"]],
            ["uuid", self._uid("lbl")],
        ])

    def add_global_label(
        self,
        name: str,
        x: float,
        y: float,
        rot: int = 0,
        shape: str = "bidirectional",
        justify: str = "left",
    ) -> None:
        pt = (round(x, 2), round(y, 2))
        self.conn_points.add(pt)
        self.elements.append([
            "global_label",
            quote(name),
            ["shape", shape],
            ["at", str(pt[0]), str(pt[1]), str(rot)],
            ["fields_autoplaced", "yes"],
            ["effects", ["font", ["size", "1.27", "1.27"]], ["justify", justify]],
            ["uuid", self._uid("glbl")],
            [
                "property",
                quote("Intersheetrefs"),
                quote("${INTERSHEET_REFS}"),
                ["at", str(pt[0]), str(pt[1]), "0"],
                ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]],
            ],
        ])

    def add_sym(
        self,
        lib_name: str,
        sym_name: str,
        ref: str,
        val: str,
        x: float,
        y: float,
        rot: int = 0,
        fp: Optional[str] = None,
        mpn: Optional[str] = None,
        lcsc: Optional[str] = None,
        in_bom: bool = True,
        on_board: bool = True,
        ref_dx: float = 0.0,
        val_dx: float = 0.0,
        val_dy: float = 0.0,
        autoplace: bool = True,
    ) -> PlacedSym:
        self.counter.claim(ref)
        x, y = round(x, 2), round(y, 2)
        full_id = self.ensure_lib_sym(lib_name, sym_name)
        pins = self.pin_cache[full_id]
        lib_sym = self.lib_symbols[full_id]

        if fp is None:
            fp_node = next(
                (p for p in lib_sym[2:] if isinstance(p, list) and p[0] == "property" and unquote(p[1]) == "Footprint"),
                None,
            )
            fp = unquote(fp_node[2]) if fp_node else ""

        sym_uid = self._uid(f"sym_{ref}")
        placed_pts = [pin_sheet_pos(x, y, rot, p["x"], p["y"]) for p in pins.values()]
        pxs = [pt[0] for pt in placed_pts] or [x]
        pys = [pt[1] for pt in placed_pts] or [y]
        min_px, max_px = min(pxs), max(pxs)
        min_py, max_py = min(pys), max(pys)

        ref_just: Optional[str] = None
        val_just: Optional[str] = None
        if lib_name.startswith("Connector"):
            fsz = "1.10"
            ref_pos = (x, round(min_py - 3.81, 2))
            val_pos = (x, round(max_py + 5.08, 2))
        elif len(pins) <= 1:
            ref_pos, val_pos, fsz = (x, round(y - 3.81, 2)), (x, round(y + 3.81, 2)), "1.15"
        elif len(pins) == 2:
            fsz = "1.05"
            if abs(max_px - min_px) < 1.0:
                ref_pos = (round(x + 2.03, 2), round(y - 0.95, 2))
                val_pos = (round(x + 2.03, 2), round(y + 0.95, 2))
                ref_just = "left"
                val_just = "left"
            else:
                ref_pos = (x, round(y - 3.81, 2))
                val_pos = (x, round(y + 3.81, 2))
        elif len(pins) == 3:
            fsz = "1.05"
            left_cnt = sum(1 for px in pxs if px < x - 1.0)
            right_cnt = sum(1 for px in pxs if px > x + 1.0)
            if right_cnt == 0:
                ref_pos = (round(x + 2.29, 2), round(y - 0.95, 2))
                val_pos = (round(x + 2.29, 2), round(y + 0.95, 2))
                ref_just = "left"
                val_just = "left"
            elif left_cnt == 0:
                ref_pos = (round(x - 2.29, 2), round(y - 0.95, 2))
                val_pos = (round(x - 2.29, 2), round(y + 0.95, 2))
                ref_just = "right"
                val_just = "right"
            else:
                ref_pos = (round(x - 1.27, 2), round(min_py - 1.52, 2))
                val_pos = (round(x - 1.27, 2), round(max_py + 1.52, 2))
                ref_just = "right"
                val_just = "right"
        else:
            fsz = "1.10"
            top_off = 7.62 if len(pins) == 9 else (5.08 if len(pins) == 5 else 2.54)
            bot_off = 6.35 if len(pins) == 9 else 2.54
            top_block = any(abs(px - x) < 2.0 and abs(py - min_py) < 1.0 for px, py in placed_pts)
            bot_block = any(abs(px - x) < 2.0 and abs(py - max_py) < 1.0 for px, py in placed_pts)
            ref_pos = (round(x - 6.35 if top_block else x, 2), round(min_py - top_off, 2))
            val_pos = (round(x + 3.81 if (bot_block and len(pins) == 9) else (x - 6.35 if bot_block else x), 2), round(max_py + bot_off, 2))
            if top_block:
                ref_just = "right"
            if bot_block:
                val_just = "left" if len(pins) == 9 else "right"

        if ref_dx:
            ref_pos = (round(ref_pos[0] + ref_dx, 2), ref_pos[1])
        if val_dx or val_dy:
            val_pos = (round(val_pos[0] + val_dx, 2), round(val_pos[1] + val_dy, 2))
        prop_ang = str((-rot) % 360) if rot in (90, 270) else "0"
        ref_eff = ["effects", ["font", ["size", fsz, fsz]]] + ([["justify", ref_just]] if ref_just else [])
        val_eff = ["effects", ["font", ["size", fsz, fsz]]] + ([["justify", val_just]] if val_just else [])
        props = [
            ["property", quote("Reference"), quote(ref), ["at", str(ref_pos[0]), str(ref_pos[1]), prop_ang], ref_eff],
            ["property", quote("Value"), quote(val), ["at", str(val_pos[0]), str(val_pos[1]), prop_ang], val_eff],
            ["property", quote("Footprint"), quote(fp), ["at", str(x), str(y), "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
            ["property", quote("Datasheet"), quote("~"), ["at", str(x), str(y), "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        ]
        if mpn:
            props.append(["property", quote("MPN"), quote(mpn), ["at", str(x), str(y), "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]])
        if lcsc:
            props.append(["property", quote("LCSC"), quote(lcsc), ["at", str(x), str(y), "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]])

        pin_entries = []
        for pnum in sorted(pins.keys(), key=lambda k: (len(k), k)):
            pin_entries.append(["pin", quote(pnum), ["uuid", self._uid(f"pin_{ref}_{pnum}")]])
            if pins[pnum]["etype"] != "no_connect":
                self.conn_points.add(pin_sheet_pos(x, y, rot, pins[pnum]["x"], pins[pnum]["y"]))

        node = [
            "symbol",
            ["lib_id", quote(full_id)],
            ["at", str(x), str(y), str(rot)],
            ["unit", "1"],
            ["exclude_from_sim", "no"],
            ["in_bom", "yes" if in_bom else "no"],
            ["on_board", "yes" if on_board else "no"],
            ["dnp", "no"],
            *([] if not autoplace else [["fields_autoplaced", "yes"]]),
            ["uuid", sym_uid],
            *props,
            *pin_entries,
            [
                "instances",
                [
                    "project",
                    quote("switchbot"),
                    [
                        "path",
                        quote(self.inst_path),
                        ["reference", quote(ref)],
                        ["unit", "1"],
                    ],
                ],
            ],
        ]
        self.elements.append(node)
        return PlacedSym(ref, x, y, rot, pins)

    def add_pwr(self, pwr_name: str, x: float, y: float, rot: int = 0) -> Tuple[float, float]:
        x, y = round(x, 2), round(y, 2)
        self.conn_points.add((x, y))
        prefix = "#FLG" if pwr_name == "PWR_FLAG" else "#PWR"
        ref = self.counter.next(prefix)
        full_id = self.ensure_lib_sym("power", pwr_name)
        sym_uid = self._uid(f"pwr_{ref}")
        hide_val = [["hide", "yes"]] if (pwr_name == "PWR_FLAG" or (pwr_name == "GND" and rot in (90, 270))) else []
        if pwr_name == "GND":
            pwr_val_y = round(y - 2.54, 2) if rot == 180 else round(y + 2.54, 2)
        elif pwr_name == "VBUS":
            pwr_val_y = round(y - 3.81, 2)
        else:
            pwr_val_y = round(y - 2.54, 2)
        node = [
            "symbol",
            ["lib_id", quote(full_id)],
            ["at", str(x), str(y), str(rot)],
            ["unit", "1"],
            ["exclude_from_sim", "no"],
            ["in_bom", "yes"],
            ["on_board", "yes"],
            ["dnp", "no"],
            ["fields_autoplaced", "yes"],
            ["uuid", sym_uid],
            ["property", quote("Reference"), quote(ref), ["at", str(x), str(round(y + 3.81, 2)), "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
            ["property", quote("Value"), quote(pwr_name), ["at", str(x), str(pwr_val_y), "0"], ["effects", ["font", ["size", "1.05", "1.05"]], *hide_val]],
            ["property", quote("Footprint"), quote(""), ["at", str(x), str(y), "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
            ["property", quote("Datasheet"), quote(""), ["at", str(x), str(y), "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
            ["pin", quote("1"), ["uuid", self._uid(f"pin_{ref}_1")]],
            [
                "instances",
                [
                    "project",
                    quote("switchbot"),
                    [
                        "path",
                        quote(self.inst_path),
                        ["reference", quote(ref)],
                        ["unit", "1"],
                    ],
                ],
            ],
        ]
        self.elements.append(node)
        return x, y

    def add_sheet_block(self, name: str, filename: str, uid: str, page: str, x: float, y: float, w: float, h: float) -> None:
        self.elements.append([
            "sheet",
            ["at", str(x), str(y)],
            ["size", str(w), str(h)],
            ["exclude_from_sim", "no"],
            ["in_bom", "yes"],
            ["on_board", "yes"],
            ["dnp", "no"],
            ["fields_autoplaced", "yes"],
            ["stroke", ["width", "0.1524"], ["type", "solid"]],
            ["fill", ["color", "0", "0", "0", "0.0000"]],
            ["uuid", quote(uid)],
            ["property", quote("Sheetname"), quote(name), ["at", str(x), str(round(y - 1.27, 2)), "0"], ["effects", ["font", ["size", "1.524", "1.524"], ["bold", "yes"]], ["justify", "left", "bottom"]]],
            ["property", quote("Sheetfile"), quote(filename), ["at", str(x), str(round(y + h + 1.27, 2)), "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["justify", "left", "top"]]],
            [
                "instances",
                [
                    "project",
                    quote("switchbot"),
                    ["path", quote(f"/{ROOT_UUID}"), ["page", quote(page)]],
                ],
            ],
        ])

    def finalize_wires(self) -> List[List]:
        split_segs: Set[Tuple[Tuple[float, float], Tuple[float, float]]] = set()
        for x1, y1, x2, y2 in self.wires:
            if y1 == y2:
                lo, hi = min(x1, x2), max(x1, x2)
                xs = sorted({x1, x2} | {px for px, py in self.conn_points if py == y1 and lo < px < hi})
                for a, b in zip(xs, xs[1:]):
                    if a != b:
                        split_segs.add(((a, y1), (b, y1)))
            elif x1 == x2:
                lo, hi = min(y1, y2), max(y1, y2)
                ys = sorted({y1, y2} | {py for px, py in self.conn_points if px == x1 and lo < py < hi})
                for a, b in zip(ys, ys[1:]):
                    if a != b:
                        split_segs.add(((x1, a), (x1, b)))
            else:
                p1, p2 = (x1, y1), (x2, y2)
                split_segs.add((min(p1, p2), max(p1, p2)))

        deg: Dict[Tuple[float, float], int] = {}
        for p1, p2 in split_segs:
            deg[p1] = deg.get(p1, 0) + 1
            deg[p2] = deg.get(p2, 0) + 1

        auto_juncs = {pt for pt, d in deg.items() if d >= 3} | self.junctions

        out: List[List] = []
        for (x1, y1), (x2, y2) in sorted(split_segs):
            out.append([
                "wire",
                ["pts", ["xy", str(x1), str(y1)], ["xy", str(x2), str(y2)]],
                ["stroke", ["width", "0"], ["type", "default"]],
                ["uuid", self._uid("wire")],
            ])
        for jx, jy in sorted(auto_juncs):
            out.append([
                "junction",
                ["at", str(jx), str(jy)],
                ["diameter", "0"],
                ["color", "0", "0", "0", "0"],
                ["uuid", self._uid("junc")],
            ])
        return out

    def build_tree(self) -> List:
        lib_syms = ["lib_symbols"] + [self.lib_symbols[k] for k in sorted(self.lib_symbols.keys())]
        wire_elems = self.finalize_wires()
        doc = [
            "kicad_sch",
            ["version", "20250114"],
            ["generator", quote("eeschema")],
            ["generator_version", quote("9.0")],
            ["uuid", quote(self.sheet_uuid)],
            ["paper", quote(self.paper)],
            [
                "title_block",
                ["title", quote(f"SwitchBot v1.0 Rev C - {self.title}")],
                ["date", quote("2026-12-13")],
                ["rev", quote("C")],
                ["company", quote("SwitchBot")],
            ],
            lib_syms,
            *self.elements,
            *wire_elems,
        ]
        if self.is_root:
            doc.append([
                "sheet_instances",
                ["path", quote("/"), ["page", quote("1")]],
            ])
        doc.append(["embedded_fonts", "no"])
        return doc

    def write(self, path: Path) -> None:
        path.write_text(format_sexpr(self.build_tree()) + "\n", encoding="utf-8")


def wire_pin_glbl(
    sb: SheetBuilder,
    sym: PlacedSym,
    pnum: str,
    name: str,
    dx: float = 5.08,
    dy: float = 0.0,
    rot: int = 0,
    shape: str = "bidirectional",
    justify: str = "left",
) -> Tuple[float, float]:
    px, py = sym.pin(pnum)
    ex, ey = round(px + dx, 2), round(py + dy, 2)
    sb.add_wire(px, py, ex, ey)
    sb.add_global_label(name, ex, ey, rot=rot, shape=shape, justify=justify)
    return ex, ey


def wire_pin_lbl(
    sb: SheetBuilder,
    sym: PlacedSym,
    pnum: str,
    name: str,
    dx: float = 5.08,
    dy: float = 0.0,
    rot: int = 0,
    justify: str = "left",
) -> Tuple[float, float]:
    px, py = sym.pin(pnum)
    ex, ey = round(px + dx, 2), round(py + dy, 2)
    sb.add_wire(px, py, ex, ey)
    sb.add_label(name, ex, ey, rot=rot, justify=justify)
    return ex, ey


def wire_pin_pwr(sb: SheetBuilder, sym: PlacedSym, pnum: str, pwr_name: str, dx: float = 0.0, dy: float = 2.54, rot: int = 0) -> None:
    px, py = sym.pin(pnum)
    ex, ey = round(px + dx, 2), round(py + dy, 2)
    sb.add_wire(px, py, ex, ey)
    sb.add_pwr(pwr_name, ex, ey, rot=rot)


def wire_pin_nc(sb: SheetBuilder, sym: PlacedSym, pnum: str) -> None:
    px, py = sym.pin(pnum)
    sb.add_nc(px, py)


# ==============================================================================
# SHEET 1: ROOT
# ==============================================================================
def build_root(cache: SymbolLibraryCache, cnt: GlobalCounter) -> None:
    sb = SheetBuilder(cache, cnt, "switchbot.kicad_sch", ROOT_UUID, "1", "Top-Level Architecture", paper="A4", is_root=True)
    sb.add_text("SwitchBot v1.0 Rev C — In-Cab RTMR Controller (Custom 3D-Printed ASA Case + Bussmann 15303-2-2-4)\nHierarchical KiCad 9 Schematic (Global Labels + Shared Power Rails)", 25.4, 20.32, size=2.3)
    positions = [
        (25.4, 45.72, 101.6, 35.56),
        (152.4, 45.72, 101.6, 35.56),
        (25.4, 96.52, 101.6, 35.56),
        (152.4, 96.52, 101.6, 35.56),
        (25.4, 147.32, 101.6, 35.56),
    ]
    for (name, fname, uid, page), (x, y, w, h) in zip(SHEETS, positions):
        sb.add_sheet_block(name, fname, uid, page, x, y, w, h)
    for idx in range(4):
        sb.add_sym("Mechanical", "MountingHole", f"H{idx + 1}", "M3_NPTH", 162.56 + idx * 17.78, 154.94, fp="MountingHole:MountingHole_3.2mm_M3_ISO14580", in_bom=False)
    sb.write(HW_DIR / "switchbot.kicad_sch")


# ==============================================================================
# SHEET 2: POWER SUPPLY, USB-C & SWITCHED BIAS RAIL
# ==============================================================================
def build_power(cache: SymbolLibraryCache, cnt: GlobalCounter) -> None:
    sb = SheetBuilder(cache, cnt, "power.kicad_sch", SHEETS[0][2], "2", "Power Supply, Protection & USB-C")

    # --- 1. Pluggable 12V Logic Feed -> 1.1A 60V PTC (F1) -> SMCJ28CA -> US1M ---
    sb.add_text("1. PLUGGABLE 12V POWER ENTRY (MICRO-FIT 3.0 2x1) -> 1.1A 60V PTC -> SMCJ28CA -> US1M", 25.4, 22.86)
    j1 = sb.add_sym("Connector_Generic_MountingPin", "Conn_02x01_MountingPin", "J1", "PWR_12V_IN", 35.56, 43.18, rot=180, fp=FP_MF_2X1, mpn="43045-0222")
    wire_pin_pwr(sb, j1, "2", "GND", dx=-5.08, dy=0)
    j1_2x, j1_2y = j1.pin("2")
    m1x, m1y = j1.pin("MP")
    sb.add_ortho(m1x, m1y, j1_2x - 5.08, j1_2y, h_first=True)
    j1x, j1y = j1.pin("1")
    f1 = sb.add_sym("Device", "Polyfuse", "F1", "1.1A_60V_PTC", 60.96, j1y, rot=90, fp=FP_FUSE2920, mpn="BSMD2920-100-60V", lcsc="C3020148")
    sb.add_ortho(j1x, j1y, *f1.pin("1"))
    sb.add_pwr("PWR_FLAG", j1x + 5.08, j1y - 2.54)
    sb.add_wire(j1x + 5.08, j1y, j1x + 5.08, j1y - 2.54)
    j1_2x, j1_2y = j1.pin("2")
    sb.add_pwr("PWR_FLAG", j1_2x - 2.54, j1_2y + 2.54)
    sb.add_wire(j1_2x - 2.54, j1_2y, j1_2x - 2.54, j1_2y + 2.54)

    d1 = sb.add_sym("switchbot", "SMCJ28CA", "D1", "SMCJ28CA", 78.74, 53.34, rot=270, fp=FP_SMC, mpn="SMCJ28CA", lcsc="C19077606")
    sb.add_ortho(*f1.pin("2"), d1.pin("1")[0], f1.pin("2")[1])
    sb.add_ortho(d1.pin("1")[0], f1.pin("2")[1], *d1.pin("1"))
    wire_pin_pwr(sb, d1, "2", "GND", dy=5.08)

    d31 = sb.add_sym("Diode", "SS36", "D31", "US1M", 106.68, f1.pin("2")[1], rot=180, fp=FP_SMA, mpn="US1M", lcsc="C412437")
    sb.add_ortho(d1.pin("1")[0], f1.pin("2")[1], *d31.pin("2"))
    d31_kx, d31_ky = d31.pin("1")
    sb.add_wire(d31_kx, d31_ky, d31_kx + 22.86, d31_ky)
    sb.add_global_label("V_12V_LOGIC", d31_kx + 22.86, d31_ky, shape="output")
    sb.add_pwr("PWR_FLAG", d31_kx + 5.08, d31_ky - 2.54)
    sb.add_wire(d31_kx + 5.08, d31_ky, d31_kx + 5.08, d31_ky - 2.54)

    c1 = sb.add_sym("Device", "C", "C1", "10uF_50V_X7R", 147.32, 55.88, fp=FP_C1206)
    wire_pin_glbl(sb, c1, "1", "V_12V_LOGIC", dx=0, dy=-2.54, rot=90)
    wire_pin_pwr(sb, c1, "2", "GND", dy=2.54)
    c2 = sb.add_sym("Device", "C", "C2", "10uF_50V_X7R", 172.72, 55.88, fp=FP_C1206)
    wire_pin_glbl(sb, c2, "1", "V_12V_LOGIC", dx=0, dy=-2.54, rot=90)
    wire_pin_pwr(sb, c2, "2", "GND", dy=2.54)
    c3 = sb.add_sym("Device", "C", "C3", "100nF_50V", 198.12, 55.88, fp=FP_C0603)
    wire_pin_glbl(sb, c3, "1", "V_12V_LOGIC", dx=0, dy=-2.54, rot=90)
    wire_pin_pwr(sb, c3, "2", "GND", dy=2.54)

    # --- 2. Always-On 5V_SYS Buck (U2: LMR36520ADDAR + SWPA6045S100MT) ---
    sb.add_text("2. ALWAYS-ON 65V->5.17V BUCK (U2 LMR36520ADDAR, 100% 125C X7R)", 25.4, 83.82)
    u2 = sb.add_sym("switchbot", "LMR36520ADDAR", "U2", "LMR36520ADDAR", 76.2, 106.68, mpn="LMR36520ADDAR", lcsc="C2879422")
    wire_pin_glbl(sb, u2, "2", "V_12V_LOGIC", dx=-2.54, justify="right")
    c4 = sb.add_sym("Device", "C", "C4", "10uF_50V_X7R", 20.32, 106.68, fp=FP_C1206)
    wire_pin_glbl(sb, c4, "1", "V_12V_LOGIC", dx=0, dy=-2.54, rot=90)
    wire_pin_pwr(sb, c4, "2", "GND", dy=2.54)
    c5 = sb.add_sym("Device", "C", "C5", "100nF_50V", 45.72, 106.68, fp=FP_C0603)
    wire_pin_glbl(sb, c5, "1", "V_12V_LOGIC", dx=0, dy=-2.54, rot=90)
    wire_pin_pwr(sb, c5, "2", "GND", dy=2.54)

    r3 = sb.add_sym("Device", "R", "R3", "100k", 63.5, 129.54, rot=90, fp=FP_R0603)
    wire_pin_glbl(sb, r3, "1", "V_12V_LOGIC", dx=-5.08, justify="right")
    wire_pin_lbl(sb, r3, "2", "U2_EN", dx=2.54)
    wire_pin_lbl(sb, u2, "3", "U2_EN", dx=-2.54, justify="right")

    c7 = sb.add_sym("Device", "C", "C7", "1uF_50V_X7R", 55.88, 139.7, fp=FP_C0603)
    sb.add_ortho(*c7.pin("1"), *u2.pin("6"), h_first=False)
    wire_pin_pwr(sb, c7, "2", "GND", dy=2.54)
    p1x, p1y = u2.pin("1")
    p9x, p9y = u2.pin("9")
    sb.add_wire(p1x, p1y, p1x, p1y + 5.08)
    sb.add_ortho(p9x, p9y, p1x, p1y + 5.08, h_first=False)
    sb.add_pwr("GND", p1x, p1y + 5.08)
    wire_pin_nc(sb, u2, "4")

    l1 = sb.add_sym("Device", "L", "L1", "10uH_3.5A", 104.14, 104.14, rot=90, fp=FP_L_5V, mpn="SWPA6045S100MT")
    l1_1x, l1_1y = l1.pin("1")
    sb.add_ortho(*u2.pin("8"), l1_1x, l1_1y)
    c6 = sb.add_sym("Device", "C", "C6", "100nF_25V", 93.98, 91.44, rot=90, fp=FP_C0603)
    sb.add_ortho(*c6.pin("1"), *u2.pin("7"), h_first=True)
    sb.add_ortho(*c6.pin("2"), l1_1x, l1_1y)

    l1_2x, l1_2y = l1.pin("2")
    sb.add_wire(l1_2x, l1_2y, 175.26, l1_2y)
    sb.add_global_label("V_5V_SYS", 175.26, l1_2y, shape="output")
    sb.add_pwr("PWR_FLAG", l1_2x + 5.08, l1_2y - 2.54)
    sb.add_wire(l1_2x + 5.08, l1_2y, l1_2x + 5.08, l1_2y - 2.54)

    r1 = sb.add_sym("Device", "R", "R1", "100k_1%", 111.76, 124.46, fp=FP_R0603)
    r2 = sb.add_sym("Device", "R", "R2", "24k_1%", 111.76, 137.16, fp=FP_R0603)
    sb.add_ortho(*r1.pin("1"), r1.pin("1")[0], l1_2y)
    sb.add_ortho(*r1.pin("2"), *r2.pin("1"))
    fb_x, fb_y = r1.pin("2")
    sb.add_wire(*u2.pin("5"), 96.52, u2.pin("5")[1])
    sb.add_ortho(96.52, u2.pin("5")[1], fb_x, fb_y, h_first=False)
    sb.add_label("U2_FB", 96.52, fb_y, justify="right")
    wire_pin_pwr(sb, r2, "2", "GND", dy=2.54)

    c8 = sb.add_sym("Device", "C", "C8", "10uF_50V_X7R", 127.0, 124.46, fp=FP_C1206)
    sb.add_ortho(*c8.pin("1"), c8.pin("1")[0], l1_2y)
    wire_pin_pwr(sb, c8, "2", "GND", dy=2.54)
    c9 = sb.add_sym("Device", "C", "C9", "10uF_50V_X7R", 147.32, 124.46, fp=FP_C1206)
    sb.add_ortho(*c9.pin("1"), c9.pin("1")[0], l1_2y)
    wire_pin_pwr(sb, c9, "2", "GND", dy=2.54)
    c10 = sb.add_sym("Device", "C", "C10", "10uF_50V_X7R", 172.72, 124.46, fp=FP_C1206)
    sb.add_ortho(*c10.pin("1"), c10.pin("1")[0], l1_2y)
    wire_pin_pwr(sb, c10, "2", "GND", dy=2.54)

    # --- 3. Sleep-Cutoff Bias Rail (V_3V3_BIAS = +3V3 via Q11 AO3401A, EN=BIAS_EN_N) & PWR LED ---
    sb.add_text("3. SLEEP-CUTOFF BIAS RAIL (Q11 AO3401A, BIAS_EN_N -> 0uA SLEEP)", 182.88, 83.82)
    q11 = sb.add_sym("Transistor_FET", "AO3401A", "Q11", "AO3401A", 205.74, 106.68, fp=FP_SOT23, mpn="AO3401A")
    q11_sx, q11_sy = q11.pin("2")
    sb.add_wire(q11_sx, q11_sy, q11_sx, q11_sy + 5.08)
    sb.add_wire(q11_sx, q11_sy + 5.08, q11_sx + 7.62, q11_sy + 5.08)
    sb.add_pwr("+3V3", q11_sx + 7.62, q11_sy + 5.08, rot=180)
    q11_dx, q11_dy = q11.pin("3")
    sb.add_wire(q11_dx, q11_dy, 261.62, q11_dy)
    sb.add_global_label("V_3V3_BIAS", 261.62, q11_dy, shape="output")
    sb.add_pwr("PWR_FLAG", q11_dx + 5.08, q11_dy - 2.54)
    sb.add_wire(q11_dx + 5.08, q11_dy, q11_dx + 5.08, q11_dy - 2.54)

    r31 = sb.add_sym("Device", "R", cnt.next("R"), "100k", 187.96, 99.06, fp=FP_R0603)
    wire_pin_pwr(sb, r31, "1", "+3V3", dy=-2.54)
    sb.add_ortho(*r31.pin("2"), *q11.pin("1"))
    wire_pin_glbl(sb, q11, "1", "BIAS_EN_N", dx=-7.62, shape="input", justify="right")

    c11 = sb.add_sym("Device", "C", "C11", "100nF_16V", 233.68, 121.92, fp=FP_C0603)
    sb.add_ortho(*c11.pin("1"), c11.pin("1")[0], q11_dy)
    wire_pin_pwr(sb, c11, "2", "GND", dy=2.54)

    r11 = sb.add_sym("Device", "R", cnt.next("R"), "1k", 251.46, 114.3, fp=FP_R0603)
    led29 = sb.add_sym("Device", "LED", "LED29", "PWR_GREEN", 251.46, 127.0, rot=90, fp=FP_LED0805, mpn="KT-0805G")
    sb.add_ortho(*r11.pin("1"), r11.pin("1")[0], q11_dy)
    sb.add_ortho(*r11.pin("2"), *led29.pin("2"))
    wire_pin_pwr(sb, led29, "1", "GND", dy=2.54)

    # --- 4. Dual SS34 OR-ing + TLV62569DBVR 2A 125C 3.3V Sync Buck -> +3V3 ---
    sb.add_text("4. 5V_SYS / USB_VBUS SS34 OR-ING & TLV62569DBVR 2A 3.33V SYNC BUCK -> +3V3", 142.24, 154.94)
    d_or1 = sb.add_sym("Diode", "SS34", "D36", "SS34", 147.32, 175.26, rot=180, fp=FP_SMA, mpn="SS34")
    wire_pin_glbl(sb, d_or1, "2", "V_5V_SYS", dx=-5.08, shape="input", justify="right")
    d_or2 = sb.add_sym("Diode", "SS34", "D37", "SS34", 147.32, 187.96, rot=180, fp=FP_SMA, mpn="SS34")
    dor2_2x, dor2_2y = d_or2.pin("2")
    sb.add_wire(dor2_2x, dor2_2y, dor2_2x - 5.08, dor2_2y)
    sb.add_wire(dor2_2x - 5.08, dor2_2y, dor2_2x - 5.08, dor2_2y - 2.54)
    sb.add_pwr("VBUS", dor2_2x - 5.08, dor2_2y - 2.54)

    or_x, or_y = 160.02, 175.26
    sb.add_ortho(*d_or1.pin("1"), or_x, or_y)
    sb.add_ortho(*d_or2.pin("1"), or_x, or_y)
    sb.add_wire(or_x, or_y, or_x + 7.62, or_y)
    sb.add_global_label("V_5V_OR", or_x + 7.62, or_y, shape="bidirectional")
    sb.add_pwr("PWR_FLAG", or_x + 2.54, or_y - 2.54)
    sb.add_wire(or_x + 2.54, or_y, or_x + 2.54, or_y - 2.54)

    c12 = sb.add_sym("Device", "C", "C12", "10uF_50V_X7R", 177.8, 200.66, fp=FP_C1206)
    wire_pin_glbl(sb, c12, "1", "V_5V_OR", dx=0, dy=-2.54, rot=90)
    wire_pin_pwr(sb, c12, "2", "GND", dy=2.54)

    u3 = sb.add_sym("switchbot", "TLV62569DBVR", "U3", "TLV62569DBVR", 205.74, 182.88, mpn="TLV62569DBVR", lcsc="C141836")
    wire_pin_glbl(sb, u3, "4", "V_5V_OR", dx=-5.08, justify="right")
    sb.add_ortho(*u3.pin("1"), *u3.pin("4"), h_first=False)
    wire_pin_pwr(sb, u3, "2", "GND", dy=2.54)

    l2 = sb.add_sym("Device", "L", "L2", "2.2uH_3.2A", 228.6, 177.8, rot=90, fp=FP_L_3V3, mpn="SWPA4018S2R2MT")
    sb.add_ortho(*u3.pin("3"), *l2.pin("1"))
    l2_2x, l2_2y = l2.pin("2")
    sb.add_wire(l2_2x, l2_2y, 304.8, l2_2y)
    sb.add_pwr("+3V3", l2_2x + 17.78, l2_2y - 2.54)
    sb.add_wire(l2_2x + 17.78, l2_2y, l2_2x + 17.78, l2_2y - 2.54)
    sb.add_pwr("PWR_FLAG", l2_2x + 5.08, l2_2y - 2.54)
    sb.add_wire(l2_2x + 5.08, l2_2y, l2_2x + 5.08, l2_2y - 2.54)

    # Feedback 100k / 22k -> 0.6V * (1 + 100/22) = 3.327V
    r4 = sb.add_sym("Device", "R", "R4", "100k_1%", 236.22, 193.04, fp=FP_R0603)
    r5 = sb.add_sym("Device", "R", "R5", "22k_1%", 236.22, 205.74, fp=FP_R0603)
    sb.add_ortho(*r4.pin("1"), r4.pin("1")[0], l2_2y)
    sb.add_ortho(*r4.pin("2"), *r5.pin("1"))
    wire_pin_pwr(sb, r5, "2", "GND", dy=2.54)
    fb3_x, fb3_y = r4.pin("2")
    sb.add_wire(*u3.pin("5"), 218.44, u3.pin("5")[1])
    sb.add_ortho(218.44, u3.pin("5")[1], fb3_x, fb3_y, h_first=False)
    sb.add_label("U3_FB", 215.9, u3.pin("5")[1])

    c13 = sb.add_sym("Device", "C", "C13", "10uF_50V_X7R", 254.0, 193.04, fp=FP_C1206)
    sb.add_ortho(*c13.pin("1"), c13.pin("1")[0], l2_2y)
    wire_pin_pwr(sb, c13, "2", "GND", dy=2.54)
    c15 = sb.add_sym("Device", "C", "C15", "10uF_50V_X7R", 279.4, 193.04, fp=FP_C1206)
    sb.add_ortho(*c15.pin("1"), c15.pin("1")[0], l2_2y)
    wire_pin_pwr(sb, c15, "2", "GND", dy=2.54)
    c14 = sb.add_sym("Device", "C", "C14", "100nF_16V", 304.8, 193.04, fp=FP_C0603)
    sb.add_ortho(*c14.pin("1"), c14.pin("1")[0], l2_2y)
    wire_pin_pwr(sb, c14, "2", "GND", dy=2.54)

    # --- 5. SMD USB-C Bench Flashing (TYPE-C-31-M-12) + USBLC6 ESD ---
    sb.add_text("5. SMD USB-C BENCH FLASHING (TYPE-C-31-M-12) & USBLC6 ESD", 25.4, 160.02)
    j16 = sb.add_sym("Connector", "USB_C_Receptacle_USB2.0_16P", "J16", "TYPE-C-31-M-12", 43.18, 193.04, fp=FP_USBC, mpn="TYPE-C-31-M-12", val_dy=-50.16)
    wire_pin_pwr(sb, j16, "S1", "GND", dy=5.08)
    wire_pin_pwr(sb, j16, "A1", "GND", dy=5.08)
    a4x, a4y = j16.pin("A4")
    sb.add_wire(a4x, a4y, a4x + 7.62, a4y)
    sb.add_wire(a4x + 7.62, a4y, a4x + 7.62, a4y - 2.54)
    sb.add_pwr("VBUS", a4x + 7.62, a4y - 2.54)
    sb.add_pwr("PWR_FLAG", a4x + 2.54, a4y + 2.54)
    sb.add_wire(a4x + 2.54, a4y, a4x + 2.54, a4y + 2.54)

    r6 = sb.add_sym("Device", "R", "R6", "5.1k", 71.12, 175.26, rot=90, fp=FP_R0603)
    sb.add_ortho(*j16.pin("A5"), *r6.pin("1"))
    wire_pin_pwr(sb, r6, "2", "GND", dx=2.54, dy=0)
    r7 = sb.add_sym("Device", "R", "R7", "5.1k", 71.12, 185.42, rot=90, fp=FP_R0603)
    sb.add_ortho(*j16.pin("B5"), *r7.pin("1"))
    wire_pin_pwr(sb, r7, "2", "GND", dx=2.54, dy=0)

    d14 = sb.add_sym("Power_Protection", "USBLC6-2SC6", "D14", "USBLC6-2SC6", 96.52, 205.74, fp=FP_SOT23_6, mpn="USBLC6-2SC6")
    sb.add_wire(*j16.pin("A6"), 76.2, j16.pin("A6")[1])
    sb.add_wire(*j16.pin("B6"), 76.2, j16.pin("B6")[1])
    sb.add_wire(76.2, j16.pin("A6")[1], 76.2, d14.pin("1")[1])
    sb.add_wire(76.2, d14.pin("1")[1], *d14.pin("1"))
    sb.add_wire(*j16.pin("A7"), 83.82, j16.pin("A7")[1])
    sb.add_wire(*j16.pin("B7"), 83.82, j16.pin("B7")[1])
    sb.add_wire(83.82, j16.pin("A7")[1], 83.82, d14.pin("3")[1])
    sb.add_wire(83.82, d14.pin("3")[1], *d14.pin("3"))
    wire_pin_pwr(sb, d14, "2", "GND", dy=5.08)
    d14_5x, d14_5y = d14.pin("5")
    sb.add_wire(d14_5x, d14_5y, d14_5x, d14_5y - 2.54)
    sb.add_wire(d14_5x, d14_5y - 2.54, d14_5x + 5.08, d14_5y - 2.54)
    sb.add_pwr("VBUS", d14_5x + 5.08, d14_5y - 2.54)
    wire_pin_glbl(sb, d14, "6", "USB_DP", dx=7.62)
    wire_pin_glbl(sb, d14, "4", "USB_DM", dx=7.62)
    wire_pin_nc(sb, j16, "A8")
    wire_pin_nc(sb, j16, "B8")

    # --- 6. VBATT_SENSE (470k/100k = 22uA + BAV99 clamp) ---
    sb.add_text("6. BATTERY VOLTAGE SENSE (470k/100k + BAV99)", 279.4, 22.86)
    r8 = sb.add_sym("Device", "R", "R8", "470k_1%", 292.1, 48.26, fp=FP_R0603)
    r9 = sb.add_sym("Device", "R", "R9", "100k_1%", 292.1, 63.5, fp=FP_R0603)
    wire_pin_glbl(sb, r8, "1", "V_12V_LOGIC", dx=0, dy=-2.54, rot=90)
    sb.add_ortho(*r8.pin("2"), *r9.pin("1"))
    vx, vy = r8.pin("2")
    sb.add_wire(vx, vy, vx + 45.72, vy)
    sb.add_global_label("VBATT_SENSE", vx + 45.72, vy, shape="output")
    wire_pin_pwr(sb, r9, "2", "GND", dy=2.54)
    c22 = sb.add_sym("Device", "C", "C22", "100nF", 307.34, 63.5, fp=FP_C0603)
    sb.add_ortho(*c22.pin("1"), vx + 15.24, vy)
    wire_pin_pwr(sb, c22, "2", "GND", dy=2.54)
    d16 = sb.add_sym("Diode", "BAV99", "D16", "BAV99", 327.66, 76.2, rot=90, fp=FP_SOT23, mpn="BAV99,215", lcsc="C2500")
    d16_2x, d16_2y = d16.pin("2")
    sb.add_wire(d16_2x, d16_2y, d16_2x - 5.08, d16_2y)
    sb.add_pwr("+3V3", d16_2x - 5.08, d16_2y)
    wire_pin_pwr(sb, d16, "1", "GND", dy=2.54)
    sb.add_wire(*d16.pin("3"), d16.pin("3")[0], vy)

    sb.write(HW_DIR / "power.kicad_sch")


# ==============================================================================
# SHEET 3: MCU & ANALOG INPUT MUX
# ==============================================================================
def build_mcu(cache: SymbolLibraryCache, cnt: GlobalCounter) -> None:
    sb = SheetBuilder(cache, cnt, "mcu_and_io.kicad_sch", SHEETS[1][2], "3", "ESP32-S3 MCU & Input MUX")

    # --- 1. ESP32-S3-WROOM-1-N8 ---
    sb.add_text("1. ESP32-S3-WROOM-1-N8 (10 DIRECT OUTPUT GPIOS, INPUT MUX, CAN-IHS, BIAS_EN_N)", 25.4, 17.78)
    u1 = sb.add_sym("RF_Module", "ESP32-S3-WROOM-1", "U1", "ESP32-S3-WROOM-1-N8", 104.14, 114.3, mpn="ESP32-S3-WROOM-1-N8", lcsc="C2913198")

    wire_pin_pwr(sb, u1, "2", "+3V3", dx=0, dy=-5.08)
    wire_pin_pwr(sb, u1, "1", "GND", dx=0, dy=5.08)

    for cx, cval, cfp in [(38.1, "10uF_50V_X7R", FP_C1206), (63.5, "100nF", FP_C0603), (81.28, "100nF", FP_C0603)]:
        c = sb.add_sym("Device", "C", cnt.next("C"), cval, cx, 50.8, fp=cfp)
        wire_pin_pwr(sb, c, "1", "+3V3", dy=-2.54)
        wire_pin_pwr(sb, c, "2", "GND", dy=2.54)

    r_en = sb.add_sym("Device", "R", cnt.next("R"), "10k", 58.42, 71.12, fp=FP_R0603)
    wire_pin_pwr(sb, r_en, "1", "+3V3", dy=-2.54)
    c_en = sb.add_sym("Device", "C", cnt.next("C"), "1uF_50V_X7R", 71.12, 81.28, fp=FP_C0603)
    wire_pin_pwr(sb, c_en, "2", "GND", dy=2.54)
    sw_rst = sb.add_sym("Switch", "SW_Push", "SW2", "RESET", 43.18, 78.74, fp=FP_SW_TS, mpn="TS-1187A-B-A-B")
    wire_pin_pwr(sb, sw_rst, "1", "GND", dx=-2.54, dy=0)
    sb.add_ortho(*r_en.pin("2"), *u1.pin("3"))
    sb.add_ortho(*c_en.pin("1"), *r_en.pin("2"))
    sb.add_ortho(*sw_rst.pin("2"), *r_en.pin("2"))

    r_boot = sb.add_sym("Device", "R", cnt.next("R"), "10k", 58.42, 99.06, fp=FP_R0603)
    wire_pin_pwr(sb, r_boot, "1", "+3V3", dy=-2.54)
    sw_boot = sb.add_sym("Switch", "SW_Push", "SW1", "BOOT", 43.18, 106.68, fp=FP_SW_TS, mpn="TS-1187A-B-A-B")
    wire_pin_pwr(sb, sw_boot, "1", "GND", dx=-2.54, dy=0)
    rb2_x, rb2_y = r_boot.pin("2")
    u27_x, u27_y = u1.pin("27")
    sb.add_wire(rb2_x, rb2_y, 66.04, rb2_y)
    sb.add_wire(66.04, rb2_y, 66.04, u27_y)
    sb.add_wire(66.04, u27_y, u27_x, u27_y)
    sb.add_ortho(*sw_boot.pin("2"), *r_boot.pin("2"))

    # Rev C Direct-GPIO Pin Map (10 outputs, 8-ch input MUX, CAN-IHS EN/TX/RX, dual RGB data, sleep BIAS_EN_N)
    pin_map = [
        ("39", "VBATT_SENSE", False, "input"),      # IO1 (ADC1_CH0)
        ("4",  "MUX1_COM", True, "input"),          # IO4 (ADC1_CH3)
        ("5",  "IGN_SENSE", False, "input"),        # IO5 (ADC1_CH4)
        ("6",  "INPUT_WAKE_N", False, "input"),     # IO6 (RTC wake)
        ("7",  "BIAS_EN_N", False, "output"),       # IO7 (active-LOW bias + RGB OE + TXD gate)
        ("18", "OUT1_CTRL", False, "output"),       # IO10
        ("19", "OUT2_CTRL", False, "output"),       # IO11
        ("20", "OUT3_CTRL", False, "output"),       # IO12
        ("21", "OUT4_CTRL", False, "output"),       # IO13
        ("22", "OUT5_CTRL", False, "output"),       # IO14
        ("8",  "OUT6_CTRL", False, "output"),       # IO15
        ("9",  "OUT7_CTRL", False, "output"),       # IO16
        ("10", "OUT8_CTRL", False, "output"),       # IO17
        ("11", "OUT9_CTRL", False, "output"),       # IO18
        ("23", "OUT10_CTRL", False, "output"),      # IO21
        ("13", "USB_DM", False, "bidirectional"),   # IO19
        ("14", "USB_DP", False, "bidirectional"),   # IO20
        ("31", "MUX_S0", True, "output"),           # IO38
        ("32", "MUX_S1", True, "output"),           # IO39
        ("33", "MUX_S2", True, "output"),           # IO40
        ("34", "CAN_EN", False, "output"),          # IO41 (HIGH=Normal, LOW=TJA1055 Standby)
        ("35", "SYS_LED_CAN", True, "output"),      # IO42
        ("15", "CAN_RX", False, "input"),           # IO3 (RTC_GPIO3 for Deep-Sleep CAN WUP wake)
        ("37", "ADDR_LED1_DATA", False, "output"),  # IO43 (TXD0, gated by Q12 RGB_OE_N)
        ("36", "ADDR_LED2_DATA", False, "output"),  # IO44 (RXD0, gated by Q12 RGB_OE_N)
        ("24", "SYS_LED_HB", True, "output"),       # IO47
        ("25", "CAN_TX", False, "output"),          # IO48
    ]
    for pnum, sig, is_local, shape in pin_map:
        px, py = u1.pin(pnum)
        dx = -22.86 if sig == "MUX1_COM" else (22.86 if sig == "SYS_LED_CAN" else (-10.16 if px < u1.x else 10.16))
        j = "right" if dx < 0 else "left"
        if is_local:
            wire_pin_lbl(sb, u1, pnum, sig, dx=dx, dy=0, rot=0, justify=j)
        else:
            wire_pin_glbl(sb, u1, pnum, sig, dx=dx, dy=0, rot=0, shape=shape, justify=j)

    # Unused / Reserved / NC pins (IO2=38 freed; ESP32-S3-WROOM-1-N8 automotive -40..+85C only)
    for pnum in ["12", "16", "17", "26", "28", "29", "30", "38"]:
        wire_pin_nc(sb, u1, pnum)

    # Boot/sleep state pull-downs (CAN_EN/CAN_TX LOW = 0uA AHCT delta-Icc & TJA1055 standby in sleep)
    for idx, (sig, is_local, rval, to_pwr) in enumerate([
        ("CAN_EN", False, "10k", "GND"),
        ("CAN_TX", False, "10k", "GND"),
        ("MUX_S0", True, "100k", "GND"),
        ("MUX_S1", True, "100k", "GND"),
        ("MUX_S2", True, "100k", "GND"),
        ("ADDR_LED1_DATA", False, "10k", "GND"),
        ("ADDR_LED2_DATA", False, "10k", "GND"),
    ]):
        rx = 165.1 + idx * 22.86
        ry = 48.26
        r = sb.add_sym("Device", "R", cnt.next("R"), rval, rx, ry, fp=FP_R0603)
        if is_local:
            wire_pin_lbl(sb, r, "1", sig, dx=0, dy=-2.54, rot=90)
        else:
            wire_pin_glbl(sb, r, "1", sig, dx=0, dy=-2.54, rot=90)
        wire_pin_pwr(sb, r, "2", to_pwr, dy=2.54)

    # --- 2. 8-Ch Analog Input MUX (U15: CD74HC4051M96) ---
    sb.add_text("2. 8-CH INPUT MUX (U15 CD74HC4051M96 -> IO4)", 185.42, 76.2)
    mux = sb.add_sym("switchbot", "CD74HC4051M96", "U15", "CD74HC4051M96", 248.92, 111.76, mpn="CD74HC4051M96", lcsc="C132065")
    wire_pin_pwr(sb, mux, "16", "+3V3", dy=-2.54)
    p7x, p7y = mux.pin("7")
    p8x, p8y = mux.pin("8")
    sb.add_wire(p7x, p7y, p7x, p7y + 5.08)
    sb.add_ortho(p8x, p8y, p7x, p7y + 5.08, h_first=False)
    sb.add_pwr("GND", p7x, p7y + 5.08)
    wire_pin_pwr(sb, mux, "6", "GND", dx=-5.08, dy=0)
    wire_pin_lbl(sb, mux, "11", "MUX_S0", dx=-7.62, justify="right")
    wire_pin_lbl(sb, mux, "10", "MUX_S1", dx=-7.62, justify="right")
    wire_pin_lbl(sb, mux, "9",  "MUX_S2", dx=-7.62, justify="right")
    wire_pin_lbl(sb, mux, "3",  "MUX1_COM", dx=-7.62, justify="right")
    c_mux = sb.add_sym("Device", "C", cnt.next("C"), "100nF", 223.52, 129.54, fp=FP_C0603)
    wire_pin_pwr(sb, c_mux, "1", "+3V3", dy=-2.54)
    wire_pin_pwr(sb, c_mux, "2", "GND", dy=2.54)
    for ch_i, pnum in enumerate(["13", "14", "15", "12", "1", "5", "2", "4"], start=1):
        wire_pin_glbl(sb, mux, pnum, f"AIN_{ch_i}", dx=7.62, shape="input")

    # --- 3. Status LEDs (V_3V3_BIAS -> GPIO sink) ---
    sb.add_text("3. STATUS LEDS (CAN / HB, 0uA SLEEP)", 297.18, 76.2)
    for lref, sig, lname, lmpn, ly in [
        ("LED31", "SYS_LED_CAN", "SYS_CAN_GRN", "KT-0805G", 93.98),
        ("LED32", "SYS_LED_HB",  "SYS_HB_AMB",  "KT-0805Y", 109.22),
    ]:
        r = sb.add_sym("Device", "R", cnt.next("R"), "1k", 309.88, ly, rot=90, fp=FP_R0603)
        led = sb.add_sym("Device", "LED", lref, lname, 325.12, ly, rot=180, fp=FP_LED0805, mpn=lmpn)
        wire_pin_glbl(sb, r, "1", "V_3V3_BIAS", dx=-5.08, shape="input", justify="right")
        sb.add_ortho(*r.pin("2"), *led.pin("2"))
        wire_pin_lbl(sb, led, "1", sig, dx=5.08)

    sb.write(HW_DIR / "mcu_and_io.kicad_sch")


# ==============================================================================
# SHEET 4: 10-CH UNIFIED LOW-SIDE OUTPUTS (AEC-Q100 SMARTFETS + 5V AHCT BUFFERS)
# ==============================================================================
def build_outputs(cache: SymbolLibraryCache, cnt: GlobalCounter) -> None:
    sb = SheetBuilder(cache, cnt, "outputs_lowside.kicad_sch", SHEETS[2][2], "4", "10-Channel Unified Low-Side Outputs")
    sb.add_text("10-CH UNIFIED OUTPUTS: SN74AHCT125DR (5.17V) -> 1k -> NCV8402ASTT1G (42V 2A SMARTFET) -> MICRO-FIT 3.0 2x5", 20.32, 17.78)

    # Single Dual-Row 3.00mm R/A Micro-Fit 3.0 header (J3 2x5: Row B 1..5 = OUT1-5, Row T 6..10 = OUT6-10)
    j3 = sb.add_sym("Connector_Generic_MountingPin", "Conn_02x05_Top_Bottom_MountingPin", "J3", "OUT_CH1_10_RTMR", 365.76, 66.04, fp=FP_MF_2X5, mpn="43045-1022")
    for ch in range(1, 6):
        wire_pin_lbl(sb, j3, str(ch), f"OUT_DRAIN_{ch}", dx=-10.16, justify="right")
    for ch in range(6, 11):
        wire_pin_lbl(sb, j3, str(ch), f"OUT_DRAIN_{ch}", dx=10.16, justify="left")
    mpx, mpy = j3.pin("MP")
    sb.add_wire(mpx, mpy, mpx + 12.7, mpy)
    sb.add_wire(mpx + 12.7, mpy, mpx + 12.7, mpy + 5.08)
    sb.add_pwr("GND", mpx + 12.7, mpy + 5.08)

    for b_idx, (uref, bx, by) in enumerate([("U16", 345.44, 121.92), ("U17", 345.44, 190.5), ("U18", 281.94, 241.3)]):
        buf = sb.add_sym("switchbot", "SN74AHCT125DR", uref, "SN74AHCT125DR", bx, by, mpn="SN74AHCT125DR", lcsc="C155176")
        wire_pin_glbl(sb, buf, "14", "V_5V_SYS", dx=0, dy=-2.54, rot=90)
        wire_pin_pwr(sb, buf, "7", "GND", dy=2.54)
        c_dec = sb.add_sym("Device", "C", cnt.next("C"), "100nF", bx + 27.94, by - 12.7, fp=FP_C0603)
        wire_pin_glbl(sb, c_dec, "1", "V_5V_SYS", dx=0, dy=-2.54, rot=90)
        wire_pin_pwr(sb, c_dec, "2", "GND", dy=2.54)
        used = 2 if uref == "U18" else 4
        gate_pins = [("1", "2", "3"), ("4", "5", "6"), ("10", "9", "8"), ("13", "12", "11")]
        for g_i, (poe, pa, py_p) in enumerate(gate_pins):
            ch_num = b_idx * 4 + g_i + 1
            oex, oey = buf.pin(poe)
            sb.add_wire(oex, oey, oex - 2.54, oey)
            sb.add_pwr("GND", oex - 2.54, oey, rot=270)
            if g_i < used:
                wire_pin_glbl(sb, buf, pa, f"OUT{ch_num}_CTRL", dx=-12.7, shape="input", justify="right")
                wire_pin_lbl(sb, buf, py_p, f"OUT{ch_num}_5V", dx=10.16)
            else:
                ax, ay = buf.pin(pa)
                sb.add_wire(ax, ay, ax - 2.54, ay)
                sb.add_pwr("GND", ax - 2.54, ay, rot=270)
                wire_pin_nc(sb, buf, py_p)

    for ch in range(1, 11):
        col = (ch - 1) // 5
        row = (ch - 1) % 5
        bx = 53.34 + col * 134.62
        by = 43.18 + row * 45.72

        # 3.3V GPIO input + 100k PD -> U16..U18 input
        gl_x, gl_y = bx - 20.32, by
        sb.add_global_label(f"OUT{ch}_CTRL", gl_x, gl_y, shape="input", justify="right")
        sb.add_wire(gl_x, gl_y, bx - 12.7, gl_y)
        r_pd = sb.add_sym("Device", "R", cnt.next("R"), "100k", bx - 12.7, gl_y + 10.16, fp=FP_R0603)
        sb.add_ortho(*r_pd.pin("1"), bx - 12.7, gl_y)
        wire_pin_pwr(sb, r_pd, "2", "GND", dy=2.54)

        # 5.17V SmartFET Driver (NCV8402ASTT1G: 1=G, 2=D/Tab, 3=S -> GND) + HW-truth ON LED (1.2k)
        q = sb.add_sym("switchbot", "NCV8402ASTT1G", f"Q{ch}", "NCV8402ASTT1G", bx + 48.26, by, mpn="NCV8402ASTT1G", lcsc="C77755")
        wire_pin_pwr(sb, q, "3", "GND", dy=2.54)

        r_g = sb.add_sym("Device", "R", cnt.next("R"), "1k", bx + 25.4, by, rot=90, fp=FP_R0603)
        sb.add_ortho(*r_g.pin("2"), *q.pin("1"))
        gx, gy = r_g.pin("1")
        sb.add_wire(gx, gy, gx - 10.16, gy)
        sb.add_label(f"OUT{ch}_5V", gx - 10.16, gy, justify="right")

        r_led = sb.add_sym("Device", "R", cnt.next("R"), "1.2k_1%", gx - 5.08, gy + 7.62, fp=FP_R0603)
        led_on = sb.add_sym("Device", "LED", cnt.next("LED"), f"OUT{ch}_ON_GRN", gx - 5.08, gy + 17.78, rot=90, fp=FP_LED0805, mpn="KT-0805G")
        sb.add_ortho(*r_led.pin("1"), gx - 5.08, gy)
        sb.add_ortho(*r_led.pin("2"), *led_on.pin("2"))
        wire_pin_pwr(sb, led_on, "1", "GND", dy=2.54)

        dx, dy = q.pin("2")
        sb.add_wire(dx, dy, dx, dy - 7.62)
        sb.add_wire(dx, dy - 7.62, dx + 20.32, dy - 7.62)
        sb.add_label(f"OUT_DRAIN_{ch}", dx + 20.32, dy - 7.62)

    sb.write(HW_DIR / "outputs_lowside.kicad_sch")


# ==============================================================================
# SHEET 5: 8-CH UNIVERSAL INPUTS & -40..+125C TLV7011 WAKE (IN1-4 ONLY)
# ==============================================================================
def build_inputs(cache: SymbolLibraryCache, cnt: GlobalCounter) -> None:
    sb = SheetBuilder(cache, cnt, "inputs_universal.kicad_sch", SHEETS[3][2], "5", "Universal Inputs & Wake")
    sb.add_text("8-CH INPUTS (1k 1206 SURGE -> SMAJ28CA -> 100k/100k/100k + BAV99) | WAKE ON IN1-4 ONLY (TLV7011 @ 1.96V)", 20.32, 16.51, size=1.5)

    j11 = sb.add_sym("Connector_Generic_MountingPin", "Conn_02x06_Top_Bottom_MountingPin", "J11", "INPUTS_KAC001_IGN", 43.18, 96.52, rot=180, fp=FP_MF_2X6, mpn="43045-1222")
    gx11 = j11.pin("10")[0] - 5.08
    for gp in ("10", "11", "12"):
        px, py = j11.pin(gp)
        sb.add_wire(px, py, gx11, py)
    sb.add_wire(gx11, j11.pin("12")[1] - 5.08, gx11, j11.pin("10")[1])
    sb.add_pwr("GND", gx11, j11.pin("12")[1] - 5.08, rot=180)
    m11x, m11y = j11.pin("MP")
    sb.add_wire(m11x, m11y, m11x + 7.62, m11y)
    sb.add_wire(m11x + 7.62, m11y, m11x + 7.62, m11y - 2.54)
    sb.add_pwr("GND", m11x + 7.62, m11y - 2.54, rot=180)

    ign_x, ign_y = j11.pin("9")
    sb.add_wire(ign_x, ign_y, ign_x - 5.08, ign_y)
    sb.add_label("IGN_TERM", ign_x - 5.08, ign_y, justify="right")

    for ch in range(1, 9):
        row = (ch - 1) % 4
        col = (ch - 1) // 4
        bx = 73.66 + col * 165.1
        by = 40.64 + row * 38.1
        tvs_ref = f"D{2 + ch}"  # D3..D10

        if ch <= 6:
            wire_pin_lbl(sb, j11, str(ch), f"IN_TERM_{ch}", dx=5.08, justify="left")
        elif ch == 8:
            p8x, p8y = j11.pin("8")
            sb.add_wire(p8x, p8y, p8x - 5.08, p8y)
            sb.add_wire(p8x - 5.08, p8y, p8x - 5.08, p8y + 5.08)
            sb.add_wire(p8x - 5.08, p8y + 5.08, p8x - 10.16, p8y + 5.08)
            sb.add_label("IN_TERM_8", p8x - 10.16, p8y + 5.08, justify="right")
        else:
            p7x, p7y = j11.pin("7")
            sb.add_wire(p7x, p7y, p7x - 2.54, p7y)
            sb.add_wire(p7x - 2.54, p7y, p7x - 2.54, p7y + 10.16)
            sb.add_wire(p7x - 2.54, p7y + 10.16, p7x - 10.16, p7y + 10.16)
            sb.add_label("IN_TERM_7", p7x - 10.16, p7y + 10.16, justify="right")

        r_surge = sb.add_sym("Device", "R", cnt.next("R"), "1k_1206", bx, by, rot=90, fp=FP_R1206)
        wire_pin_lbl(sb, r_surge, "1", f"IN_TERM_{ch}", dx=-5.08, justify="right")

        tvs = sb.add_sym("switchbot", "SMAJ28CA", tvs_ref, "SMAJ28CA", bx + 17.78, by + 12.7, rot=270, fp=FP_SMA, mpn="SMAJ28CA", lcsc="C19077546")
        sb.add_ortho(*r_surge.pin("2"), *tvs.pin("1"))
        sb.add_label(f"IN_PROT_{ch}", bx + 17.78, by - 2.54)
        sb.add_wire(bx + 17.78, by, bx + 17.78, by - 2.54)
        wire_pin_pwr(sb, tvs, "2", "GND", dy=2.54)

        r_ser = sb.add_sym("Device", "R", cnt.next("R"), "100k_1%", bx + 35.56, by, rot=90, fp=FP_R0603)
        sb.add_ortho(*r_ser.pin("1"), *tvs.pin("1"))

        node_x, node_y = round(r_ser.pin("2")[0] + 12.7, 2), round(r_ser.pin("2")[1], 2)
        sb.add_wire(*r_ser.pin("2"), node_x + 40.64, node_y)
        sb.add_global_label(f"AIN_{ch}", node_x + 40.64, node_y, shape="output")

        r_pu = sb.add_sym("Device", "R", cnt.next("R"), "100k_1%", node_x, node_y - 8.89, fp=FP_R0603)
        wire_pin_pwr(sb, r_pu, "1", "+3V3", dy=-2.54)
        sb.add_ortho(*r_pu.pin("2"), node_x, node_y)

        r_pd = sb.add_sym("Device", "R", cnt.next("R"), "100k_1%", node_x, node_y + 10.16, fp=FP_R0603)
        sb.add_ortho(*r_pd.pin("1"), node_x, node_y)

        c_f = sb.add_sym("Device", "C", cnt.next("C"), "10nF", node_x + 12.7, node_y + 10.16, fp=FP_C0603)
        sb.add_ortho(*c_f.pin("1"), node_x + 12.7, node_y)
        sb.add_ortho(*r_pd.pin("2"), *c_f.pin("2"))
        wire_pin_pwr(sb, c_f, "2", "GND", dy=2.54)

        cl = sb.add_sym("Diode", "BAV99", cnt.next("D"), "BAV99", node_x + 30.48, node_y + 12.7, rot=90, fp=FP_SOT23, mpn="BAV99,215", lcsc="C2500")
        wire_pin_lbl(sb, cl, "2", "V_ADC_CLAMP", dx=0, dy=-2.54, rot=90)
        wire_pin_pwr(sb, cl, "1", "GND", dy=2.54)
        sb.add_wire(*cl.pin("3"), cl.pin("3")[0], node_y)

    # Micropower Diode-OR GND-Switch Wakeup on IN1-IN4 ONLY (IN5-IN8 stay safe for active-HIGH +12V)
    sb.add_text("DEEP-SLEEP GND-SWITCH WAKE ON IN1-4 ONLY (4x 1N4148WS -> 47k PU -> TLV7011DCKR -40..+125C @ 1.96V REF)", 15.24, 231.14, size=1.4)
    wake_bus_y = 266.7
    r_wpu = sb.add_sym("Device", "R", cnt.next("R"), "47k", 40.64, 254.0, fp=FP_R0603)
    wire_pin_pwr(sb, r_wpu, "1", "+3V3", dy=-2.54)
    sb.add_ortho(*r_wpu.pin("2"), 40.64, wake_bus_y)
    sb.add_wire(40.64, wake_bus_y, 203.2, wake_bus_y)
    sb.add_label("WAKE_DIODE_OR", 45.72, wake_bus_y)

    for idx in range(4):
        dx = 66.04 + idx * 22.86
        dw = sb.add_sym("Diode", "1N4148WS", cnt.next("D"), "1N4148WS", dx, 256.54, rot=270, fp=FP_SOD323, mpn="1N4148WS")
        wire_pin_lbl(sb, dw, "1", f"IN_PROT_{idx + 1}", dx=0, dy=-5.08, rot=90)
        sb.add_ortho(*dw.pin("2"), dx, wake_bus_y)

    # Reference divider: 330k / 470k -> 3.33V * 470 / 800 = 1.956V (-40C margin across D64-67 & 1k surge R)
    r_ref1 = sb.add_sym("Device", "R", cnt.next("R"), "330k_1%", 180.34, 243.84, fp=FP_R0603)
    r_ref2 = sb.add_sym("Device", "R", cnt.next("R"), "470k_1%", 180.34, 256.54, fp=FP_R0603)
    wire_pin_pwr(sb, r_ref1, "1", "+3V3", dy=-2.54)
    sb.add_ortho(*r_ref1.pin("2"), *r_ref2.pin("1"))
    wire_pin_pwr(sb, r_ref2, "2", "GND", dy=2.54)
    rx, ry = r_ref1.pin("2")
    sb.add_wire(rx, ry, rx + 7.62, ry)
    sb.add_label("WAKE_VREF", rx + 7.62, ry)
    c_ref = sb.add_sym("Device", "C", cnt.next("C"), "10nF", 195.58, 256.54, fp=FP_C0603)
    sb.add_ortho(*c_ref.pin("1"), rx + 7.62, ry)
    wire_pin_pwr(sb, c_ref, "2", "GND", dy=2.54)

    r_wprot = sb.add_sym("Device", "R", cnt.next("R"), "47k", 210.82, 256.54, rot=90, fp=FP_R0603)
    sb.add_ortho(203.2, wake_bus_y, *r_wprot.pin("1"), h_first=False)

    u25 = sb.add_sym("switchbot", "TLV7011DCKR", "U25", "TLV7011DCKR", 254.0, 259.08, mpn="TLV7011DCKR", lcsc="C193688")
    wire_pin_pwr(sb, u25, "5", "+3V3", dy=-2.54)
    wire_pin_pwr(sb, u25, "2", "GND", dy=2.54)
    c_u25 = sb.add_sym("Device", "C", cnt.next("C"), "100nF", 238.76, 246.38, fp=FP_C0603)
    wire_pin_pwr(sb, c_u25, "1", "+3V3", dy=-2.54)
    wire_pin_pwr(sb, c_u25, "2", "GND", dy=2.54)
    sb.add_ortho(*r_wprot.pin("2"), *u25.pin("3"))
    wire_pin_lbl(sb, u25, "4", "WAKE_VREF", dx=-5.08, justify="right")
    wire_pin_glbl(sb, u25, "1", "INPUT_WAKE_N", dx=7.62, shape="output")

    cl_w = sb.add_sym("Diode", "BAV99", cnt.next("D"), "BAV99", 220.98, 241.3, rot=90, fp=FP_SOT23, mpn="BAV99,215", lcsc="C2500")
    wire_pin_lbl(sb, cl_w, "2", "V_ADC_CLAMP", dx=0, dy=-2.54, rot=90)
    wire_pin_pwr(sb, cl_w, "1", "GND", dx=-5.08, dy=0)
    sb.add_wire(*cl_w.pin("3"), cl_w.pin("3")[0], 256.54)

    # Dedicated Ignition / ACC Wakeup (1k 1206 -> D11 SMAJ28CA -> 47k/22k + BAV99 -> V_ADC_CLAMP)
    sb.add_text("DEDICATED IGNITION / ACC WAKE (1k 1206 -> SMAJ28CA -> 47k/22k + BAV99)", 279.4, 226.06, size=1.4)
    r_igs = sb.add_sym("Device", "R", cnt.next("R"), "1k_1206", 287.02, 241.3, rot=90, fp=FP_R1206)
    wire_pin_lbl(sb, r_igs, "1", "IGN_TERM", dx=-5.08, justify="right")
    d11 = sb.add_sym("switchbot", "SMAJ28CA", "D11", "SMAJ28CA", 304.8, 254.0, rot=270, fp=FP_SMA, mpn="SMAJ28CA", lcsc="C19077546")
    sb.add_ortho(*r_igs.pin("2"), *d11.pin("1"))
    wire_pin_pwr(sb, d11, "2", "GND", dy=2.54)

    r_ig1 = sb.add_sym("Device", "R", cnt.next("R"), "47k", 322.58, 241.3, rot=90, fp=FP_R0603)
    sb.add_ortho(*r_ig1.pin("1"), *d11.pin("1"))
    ig_x, ig_y = round(r_ig1.pin("2")[0] + 15.24, 2), round(r_ig1.pin("2")[1], 2)
    sb.add_wire(*r_ig1.pin("2"), ig_x + 40.64, ig_y)
    sb.add_global_label("IGN_SENSE", ig_x + 40.64, ig_y, shape="output")

    r_ig2 = sb.add_sym("Device", "R", cnt.next("R"), "22k_1%", ig_x, ig_y + 12.7, fp=FP_R0603)
    sb.add_ortho(*r_ig2.pin("1"), ig_x, ig_y)
    wire_pin_pwr(sb, r_ig2, "2", "GND", dy=2.54)

    c_ig = sb.add_sym("Device", "C", cnt.next("C"), "100nF", ig_x + 15.24, ig_y + 12.7, fp=FP_C0603)
    sb.add_ortho(*c_ig.pin("1"), ig_x + 15.24, ig_y)
    wire_pin_pwr(sb, c_ig, "2", "GND", dy=2.54)

    cl_ig = sb.add_sym("Diode", "BAV99", cnt.next("D"), "BAV99", ig_x + 30.48, ig_y + 12.7, rot=90, fp=FP_SOT23, mpn="BAV99,215", lcsc="C2500")
    wire_pin_lbl(sb, cl_ig, "2", "V_ADC_CLAMP", dx=0, dy=-2.54, rot=90)
    wire_pin_pwr(sb, cl_ig, "1", "GND", dy=2.54)
    sb.add_wire(*cl_ig.pin("3"), cl_ig.pin("3")[0], ig_y)
    sb.add_wire(ig_x + 35.56, ig_y, ig_x + 40.64, ig_y)

    # Matched Sziklai Active Clamp Bus V_ADC_CLAMP (~2.81V w/ 24k/100k for BAV99 Vf margin)
    sb.add_text("SHARED ACTIVE CLAMP BUS (~2.81V V_ADC_CLAMP)", 15.24, 171.45, size=1.3)
    q_clamp = sb.add_sym("Transistor_BJT", "MMBT3906", "Q13", "SS8550", 55.88, 203.2, rot=180, fp=FP_SOT23, mpn="SS8550", lcsc="C8542")
    clamp_y = 193.04
    cl_e_x, cl_e_y = q_clamp.pin("2")
    sb.add_ortho(cl_e_x, cl_e_y, cl_e_x, clamp_y)
    sb.add_wire(15.24, clamp_y, cl_e_x, clamp_y)
    sb.add_label("V_ADC_CLAMP", 27.94, clamp_y)

    q_ref = sb.add_sym("Transistor_BJT", "MMBT3906", "Q15", "SS8550", 71.12, 187.96, rot=180, fp=FP_SOT23, mpn="SS8550", lcsc="C8542")
    wire_pin_pwr(sb, q_ref, "2", "+3V3", dy=-2.54)
    q15_cx, q15_cy = q_ref.pin("3")
    q15_bx, q15_by = q_ref.pin("1")
    sb.add_ortho(q15_cx, q15_cy, q15_cx, 195.58)
    sb.add_ortho(q15_bx, q15_by, q15_cx, 195.58, h_first=False)
    sb.add_wire(q15_bx, 195.58, q15_bx + 5.08, 195.58)
    sb.add_label("V_CLAMP_D", q15_bx + 5.08, 195.58)

    r_cb1 = sb.add_sym("Device", "R", cnt.next("R"), "24k_1%", q15_cx, 199.39, fp=FP_R0603)
    sb.add_ortho(*r_cb1.pin("1"), q15_cx, 195.58)
    sb.add_wire(*r_cb1.pin("2"), q15_cx, 205.74)
    sb.add_ortho(*q_clamp.pin("1"), q15_cx, 205.74, h_first=False)
    sb.add_label("V_CLAMP_B", 64.77, 205.74, rot=90)

    r_cb2 = sb.add_sym("Device", "R", cnt.next("R"), "100k_1%", q15_cx, 213.36, fp=FP_R0603)
    sb.add_ortho(*r_cb2.pin("1"), q15_cx, 205.74)
    wire_pin_pwr(sb, r_cb2, "2", "GND", dy=2.54)

    cl_c_x, cl_c_y = q_clamp.pin("3")
    sb.add_wire(cl_c_x, cl_c_y, cl_c_x, 228.6)
    sb.add_label("V_CLAMP_G", cl_c_x, 214.63)
    r_q14_pd = sb.add_sym("Device", "R", cnt.next("R"), "100k", 45.72, 214.63, fp=FP_R0603)
    sb.add_ortho(*r_q14_pd.pin("1"), cl_c_x, 214.63)

    q_shunt = sb.add_sym("Transistor_BJT", "MMBT3904", "Q14", "SS8050", 40.64, 210.82, fp=FP_SOT23, mpn="SS8050", lcsc="C2150")
    sb.add_ortho(*q_shunt.pin("3"), q_shunt.pin("3")[0], clamp_y)
    q14_ex, q14_ey = q_shunt.pin("2")
    r115_2x, r115_2y = r_q14_pd.pin("2")
    sb.add_ortho(q14_ex, q14_ey, r115_2x, 220.98, h_first=False)
    sb.add_wire(r115_2x, r115_2y, r115_2x, 220.98)
    sb.add_pwr("GND", r115_2x, 220.98)
    q14_bx, q14_by = q_shunt.pin("1")
    sb.add_wire(q14_bx, q14_by, 33.02, q14_by)
    sb.add_wire(33.02, q14_by, 33.02, 228.6)
    sb.add_wire(cl_c_x, 228.6, 33.02, 228.6)

    r_cp = sb.add_sym("Device", "R", cnt.next("R"), "100k", 20.32, 185.42, fp=FP_R0603)
    wire_pin_pwr(sb, r_cp, "1", "+3V3", dy=-2.54)
    sb.add_ortho(*r_cp.pin("2"), 20.32, clamp_y)

    c_comp = sb.add_sym("Device", "C", cnt.next("C"), "100nF", 27.94, 201.93, fp=FP_C0603)
    sb.add_ortho(*c_comp.pin("1"), 27.94, clamp_y)
    sb.add_ortho(*c_comp.pin("2"), 27.94, 210.82)
    sb.add_wire(27.94, 210.82, 33.02, 210.82)

    c_clamp = sb.add_sym("Device", "C", cnt.next("C"), "10nF", 15.24, 201.93, fp=FP_C0603)
    sb.add_ortho(*c_clamp.pin("1"), 15.24, clamp_y)
    wire_pin_pwr(sb, c_clamp, "2", "GND", dy=2.54)

    sb.write(HW_DIR / "inputs_universal.kicad_sch")


# ==============================================================================
# SHEET 6: JEEP JK ISO 11898-3 CAN-IHS (TJA1055T/1J) & SHORT-PROOF 5V RGB DATA
# ==============================================================================
def build_can_rgb(cache: SymbolLibraryCache, cnt: GlobalCounter) -> None:
    sb = SheetBuilder(cache, cnt, "can_and_rgb.kicad_sch", SHEETS[4][2], "6", "CAN-IHS & RGB Data")

    # --- 1. Jeep JK ISO 11898-3 Fault-Tolerant CAN-IHS (125 kbps, TJA1055T/1J) ---
    sb.add_text("1. JEEP JK ISO 11898-3 CAN-IHS (TJA1055T/1J + 5.1k RTH/RTL + ACT45B + 2x 100pF C0G)", 20.32, 20.32)

    # Q12 SS8050 inverts 3.3V V_3V3_BIAS -> 5.17V RGB_OE_N (gates CAN_TX + RGB CH1/2 in deep sleep)
    q12 = sb.add_sym("Transistor_BJT", "MMBT3904", "Q12", "SS8050", 60.96, 132.08, fp=FP_SOT23, mpn="SS8050", lcsc="C2150")
    r_q12_b = sb.add_sym("Device", "R", cnt.next("R"), "10k", 43.18, 132.08, rot=90, fp=FP_R0603)
    wire_pin_glbl(sb, r_q12_b, "1", "V_3V3_BIAS", dx=-5.08, shape="input", justify="right")
    sb.add_ortho(*r_q12_b.pin("2"), *q12.pin("1"))
    r_q12_pd = sb.add_sym("Device", "R", cnt.next("R"), "100k", 50.8, 142.24, fp=FP_R0603)
    sb.add_ortho(*r_q12_pd.pin("1"), 50.8, q12.pin("1")[1])
    wire_pin_pwr(sb, r_q12_pd, "2", "GND", dy=2.54)
    wire_pin_pwr(sb, q12, "2", "GND", dy=2.54)
    q12_cx, q12_cy = q12.pin("3")
    sb.add_wire(q12_cx, q12_cy, q12_cx, q12_cy - 5.08)
    sb.add_label("RGB_OE_N", q12_cx, q12_cy - 5.08)
    r_q12_pu = sb.add_sym("Device", "R", cnt.next("R"), "100k", q12_cx + 7.62, q12_cy - 10.16, fp=FP_R0603)
    wire_pin_glbl(sb, r_q12_pu, "1", "V_5V_SYS", dx=-2.54, dy=0, rot=0, shape="input", justify="right")
    sb.add_ortho(*r_q12_pu.pin("2"), q12_cx, q12_cy - 5.08, h_first=False)

    # U19 SN74AHCT125DR: 5.17V CMOS level shifter for CAN_TX, CAN_EN, ADDR_LED1_DATA, ADDR_LED2_DATA
    u19 = sb.add_sym("switchbot", "SN74AHCT125DR", "U19", "SN74AHCT125DR", 76.2, 86.36, mpn="SN74AHCT125DR", lcsc="C155176")
    wire_pin_glbl(sb, u19, "14", "V_5V_SYS", dx=0, dy=-2.54, rot=90)
    wire_pin_pwr(sb, u19, "7", "GND", dy=2.54)
    c_u19 = sb.add_sym("Device", "C", cnt.next("C"), "100nF", 93.98, 121.92, fp=FP_C0603)
    wire_pin_glbl(sb, c_u19, "1", "V_5V_SYS", dx=0, dy=-2.54, rot=90)
    wire_pin_pwr(sb, c_u19, "2", "GND", dy=2.54)

    # Shared vertical RGB_OE_N bus left of U19 (terminates cleanly in open space above pin 1, zero label overlap)
    oe_bus_x = round(u19.pin("1")[0] - 5.08, 2)
    oe_top_y = round(u19.pin("1")[1] - 5.08, 2)
    oe_bot_y = u19.pin("13")[1]
    sb.add_wire(oe_bus_x, oe_top_y, oe_bus_x, oe_bot_y)
    for op in ("1", "10", "13"):
        ox, oy = u19.pin(op)
        sb.add_wire(ox, oy, oe_bus_x, oy)
    sb.add_label("RGB_OE_N", oe_bus_x, oe_top_y, justify="right")

    wire_pin_glbl(sb, u19, "2", "CAN_TX", dx=-20.32, shape="input", justify="right")
    wire_pin_lbl(sb, u19, "3", "CAN_TX_5V", dx=7.62)
    r_ctx_pu = sb.add_sym("Device", "R", cnt.next("R"), "100k", 93.98, 60.96, fp=FP_R0603)
    wire_pin_glbl(sb, r_ctx_pu, "1", "V_5V_SYS", dx=0, dy=-2.54, rot=90)
    sb.add_ortho(*r_ctx_pu.pin("2"), *u19.pin("3"), h_first=False)

    o4x, o4y = u19.pin("4")
    sb.add_wire(o4x, o4y, o4x - 2.54, o4y)
    sb.add_pwr("GND", o4x - 2.54, o4y, rot=270)
    wire_pin_glbl(sb, u19, "5", "CAN_EN", dx=-20.32, shape="input", justify="right")
    wire_pin_lbl(sb, u19, "6", "CAN_EN_5V", dx=7.62)

    wire_pin_glbl(sb, u19, "9", "ADDR_LED1_DATA", dx=-20.32, shape="input", justify="right")
    wire_pin_lbl(sb, u19, "8", "RGB_D1_5V", dx=7.62)

    wire_pin_glbl(sb, u19, "12", "ADDR_LED2_DATA", dx=-20.32, shape="input", justify="right")
    wire_pin_lbl(sb, u19, "11", "RGB_D2_5V", dx=7.62)

    # U14 TJA1055T/1J (exact NXP SO14: 1=INH, 2=TXD, 3=RXD, 4=~ERR, 5=~STB, 6=EN, 7=WAKE, 8=RTH, 9=RTL, 10=VCC, 11=CANH, 12=CANL, 13=GND, 14=BAT)
    u14 = sb.add_sym("switchbot", "TJA1055T_1J", "U14", "TJA1055T/1J", 137.16, 71.12, mpn="TJA1055T/1J", lcsc="C2671225")
    wire_pin_glbl(sb, u14, "10", "V_5V_SYS", dx=0, dy=-7.62, rot=90)
    wire_pin_glbl(sb, u14, "14", "V_12V_LOGIC", dx=-2.54, dy=-7.62, rot=90)
    wire_pin_glbl(sb, u14, "7", "V_12V_LOGIC", dx=2.54, dy=-7.62, rot=90)
    wire_pin_pwr(sb, u14, "13", "GND", dy=2.54)
    wire_pin_lbl(sb, u14, "2", "CAN_TX_5V", dx=-7.62, justify="right")
    wire_pin_lbl(sb, u14, "6", "CAN_EN_5V", dx=-7.62, justify="right")
    wire_pin_lbl(sb, u14, "5", "CAN_EN_5V", dx=-7.62, justify="right")
    wire_pin_nc(sb, u14, "1")
    wire_pin_nc(sb, u14, "4")

    # RXD 5.17V -> 3.06V divider (47k / 68k -> CAN_RX IO3; ~45uA in sleep)
    r_rx1 = sb.add_sym("Device", "R", cnt.next("R"), "47k", 114.3, 127.0, rot=90, fp=FP_R0603)
    sb.add_ortho(*u14.pin("3"), *r_rx1.pin("1"), h_first=True)
    rxn_x, rxn_y = r_rx1.pin("2")
    sb.add_wire(rxn_x, rxn_y, rxn_x + 12.7, rxn_y)
    sb.add_global_label("CAN_RX", rxn_x + 12.7, rxn_y, shape="output")
    r_rx2 = sb.add_sym("Device", "R", cnt.next("R"), "68k", rxn_x + 5.08, rxn_y + 10.16, fp=FP_R0603)
    sb.add_ortho(*r_rx2.pin("1"), rxn_x + 5.08, rxn_y)
    wire_pin_pwr(sb, r_rx2, "2", "GND", dy=2.54)

    c_can1 = sb.add_sym("Device", "C", cnt.next("C"), "100nF", 119.38, 152.4, fp=FP_C0603)
    wire_pin_glbl(sb, c_can1, "1", "V_5V_SYS", dx=0, dy=-2.54, rot=90)
    wire_pin_pwr(sb, c_can1, "2", "GND", dy=2.54)
    c_can2 = sb.add_sym("Device", "C", cnt.next("C"), "100nF_50V", 137.16, 152.4, fp=FP_C0603)
    wire_pin_glbl(sb, c_can2, "1", "V_12V_LOGIC", dx=0, dy=-2.54, rot=90)
    wire_pin_pwr(sb, c_can2, "2", "GND", dy=2.54)

    # ISO 11898-3 termination resistors: RTH -> 5.1k -> CANH (11), RTL -> 5.1k -> CANL (12) -> ACT45B-510 CMC -> J12 (2x2)
    r_rth = sb.add_sym("Device", "R", cnt.next("R"), "5.1k", 162.56, 66.04, rot=90, fp=FP_R0603)
    sb.add_ortho(*u14.pin("8"), *r_rth.pin("1"))
    sb.add_ortho(*r_rth.pin("2"), *u14.pin("11"), h_first=False)
    r_rtl = sb.add_sym("Device", "R", cnt.next("R"), "5.1k", 162.56, 76.2, rot=90, fp=FP_R0603)
    sb.add_ortho(*u14.pin("9"), *r_rtl.pin("1"))
    sb.add_ortho(*r_rtl.pin("2"), *u14.pin("12"), h_first=False)

    l3 = sb.add_sym("Filter", "Choke_CommonMode_FerriteCore_1234", "L3", "ACT45B-510", 190.5, 71.12, fp=FP_L_CMC, mpn="ACT45B-510-2P-TL003")
    sb.add_ortho(*u14.pin("11"), *l3.pin("1"))
    canl_x, canl_py = u14.pin("12")
    l3_3x, l3_3y = l3.pin("3")
    sb.add_wire(canl_x, canl_py, l3_3x - 7.62, canl_py)
    sb.add_ortho(l3_3x - 7.62, canl_py, l3_3x, l3_3y, h_first=False)

    j12 = sb.add_sym("Connector_Generic_MountingPin", "Conn_02x02_Top_Bottom_MountingPin", "J12", "CAN_IHS_BUS", 236.22, 71.12, fp=FP_MF_2X2, mpn="43045-0422")
    j12_gx = j12.pin("3")[0] + 7.62
    for gp in ("3", "4"):
        px, py = j12.pin(gp)
        sb.add_wire(px, py, j12_gx, py)
    m12x, m12y = j12.pin("MP")
    sb.add_ortho(m12x, m12y, j12_gx, j12.pin("4")[1] + 5.08)
    sb.add_wire(j12_gx, j12.pin("3")[1], j12_gx, j12.pin("4")[1] + 5.08)
    sb.add_pwr("GND", j12_gx, j12.pin("4")[1] + 5.08)

    canh_y = l3.pin("2")[1]
    canl_y = l3.pin("4")[1]
    sb.add_ortho(*l3.pin("2"), *j12.pin("1"))
    sb.add_ortho(*l3.pin("4"), *j12.pin("2"), h_first=False)
    sb.add_label("CAN_BUS_H", 205.74, canh_y)
    sb.add_label("CAN_BUS_L", 205.74, canl_y)

    c_ce1 = sb.add_sym("Device", "C", cnt.next("C"), "100pF_50V", 210.82, round(canh_y - 12.7, 2), rot=180, fp=FP_C0603, ref_dx=-4.06, val_dx=-4.06)
    sb.add_ortho(*c_ce1.pin("1"), 210.82, canh_y)
    wire_pin_pwr(sb, c_ce1, "2", "GND", dy=-2.54, rot=180)
    c_ce2 = sb.add_sym("Device", "C", cnt.next("C"), "100pF_50V", 210.82, round(canl_y + 12.7, 2), fp=FP_C0603)
    sb.add_ortho(*c_ce2.pin("1"), 210.82, canl_y)
    wire_pin_pwr(sb, c_ce2, "2", "GND", dy=2.54)

    # --- 2. Dual Short-Proof Fast 5V RGB Data Ports (300R 1206 -> BAV99 + 1SMB5916B 4.3V 1.5W -> 50mA 60V PTC -> J13 2x3) ---
    sb.add_text("2. DUAL SHORT-PROOF 5V RGB (U19 AHCT125 -> 300R 1206 -> BAV99/1SMB5916B 4.3V 1.5W -> 50mA 60V PTC -> J13 2x3)", 198.12, 121.92, size=1.4)
    j13 = sb.add_sym("Connector_Generic_MountingPin", "Conn_02x03_Top_Bottom_MountingPin", "J13", "ADDR_RGB_DATA", 370.84, 165.1, fp=FP_MF_2X3, mpn="43045-0622")
    wire_pin_lbl(sb, j13, "1", "RGB_D1_OUT", dx=-7.62, justify="right")
    wire_pin_lbl(sb, j13, "3", "RGB_D2_OUT", dx=-7.62, justify="right")
    p2x, p2y = j13.pin("2")
    sb.add_wire(p2x, p2y, p2x - 2.54, p2y)
    sb.add_pwr("GND", p2x - 2.54, p2y, rot=270)
    j13_gx = j13.pin("4")[0] + 7.62
    for gp in ("4", "5", "6"):
        px, py = j13.pin(gp)
        sb.add_wire(px, py, j13_gx, py)
    m13x, m13y = j13.pin("MP")
    sb.add_ortho(m13x, m13y, j13_gx, j13.pin("6")[1] + 5.08)
    sb.add_wire(j13_gx, j13.pin("4")[1], j13_gx, j13.pin("6")[1] + 5.08)
    sb.add_pwr("GND", j13_gx, j13.pin("6")[1] + 5.08)

    # Shared 4.3V 1.5W SMB Zener clamp rail V_RGB_CLAMP (1SMB5916B D12)
    dz = sb.add_sym("Device", "D_Zener", "D12", "1SMB5916B", 243.84, 175.26, rot=270, fp=FP_SMB, mpn="1SMB5916B", lcsc="C713625")
    dz_kx, dz_ky = dz.pin("1")
    sb.add_wire(dz_kx, dz_ky, dz_kx, dz_ky - 5.08)
    sb.add_label("V_RGB_CLAMP", dz_kx, dz_ky - 5.08)
    wire_pin_pwr(sb, dz, "2", "GND", dy=2.54)

    for idx, (fref, sig_5v, sig_out, py) in enumerate([
        ("F2", "RGB_D1_5V", "RGB_D1_OUT", 147.32),
        ("F3", "RGB_D2_5V", "RGB_D2_OUT", 195.58),
    ]):
        r_in = sb.add_sym("Device", "R", cnt.next("R"), "300_1206", 269.24, py, rot=90, fp=FP_R1206)
        wire_pin_lbl(sb, r_in, "1", sig_5v, dx=-7.62, justify="right")
        nx, ny = round(r_in.pin("2")[0] + 15.24, 2), round(r_in.pin("2")[1], 2)

        cl = sb.add_sym("Diode", "BAV99", cnt.next("D"), "BAV99", nx, ny + 12.7, rot=90, fp=FP_SOT23, mpn="BAV99,215", lcsc="C2500")
        wire_pin_lbl(sb, cl, "2", "V_RGB_CLAMP", dx=0, dy=-2.54, rot=90)
        wire_pin_pwr(sb, cl, "1", "GND", dy=2.54)
        sb.add_wire(*cl.pin("3"), cl.pin("3")[0], ny)

        ptc = sb.add_sym("Device", "Polyfuse", fref, "50mA_60V_PTC", nx + 22.86, ny, rot=90, fp=FP_R1206, mpn="SMD1206P005TF", lcsc="C20797")
        sb.add_wire(*r_in.pin("2"), *ptc.pin("1"))
        wire_pin_lbl(sb, ptc, "2", sig_out, dx=7.62)

    sb.write(HW_DIR / "can_and_rgb.kicad_sch")


def main() -> None:
    cache = SymbolLibraryCache(CUSTOM_LIB)
    cnt = GlobalCounter()
    build_root(cache, cnt)
    build_power(cache, cnt)
    build_mcu(cache, cnt)
    build_outputs(cache, cnt)
    build_inputs(cache, cnt)
    build_can_rgb(cache, cnt)
    print("Successfully generated all 6 KiCad 9 Rev C schematic sheets!")


if __name__ == "__main__":
    main()
