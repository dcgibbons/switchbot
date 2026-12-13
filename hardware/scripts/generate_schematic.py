#!/usr/bin/env python3
"""Generate the complete 6-sheet KiCad 9 hierarchical schematic for SwitchBot v1.0 Rev B."""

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
    ("MCU, MUX & Shift Registers", "mcu_and_io.kicad_sch", "a1000000-0000-4000-8000-000000000003", "3"),
    ("8-CH PROFET Outputs", "outputs_profet.kicad_sch", "a1000000-0000-4000-8000-000000000004", "4"),
    ("8-CH Universal Inputs & Wake", "inputs_universal.kicad_sch", "a1000000-0000-4000-8000-000000000005", "5"),
    ("Jeep JK CAN-IHS & RGB Shows", "can_and_rgb.kicad_sch", "a1000000-0000-4000-8000-000000000006", "6"),
]

# Verified KiCad 9 Footprints
FP_R0603 = "Resistor_SMD:R_0603_1608Metric"
FP_R0805 = "Resistor_SMD:R_0805_2012Metric"
FP_C0603 = "Capacitor_SMD:C_0603_1608Metric"
FP_C0805 = "Capacitor_SMD:C_0805_2012Metric"
FP_C1206 = "Capacitor_SMD:C_1206_3216Metric"
FP_CELEC = "Capacitor_SMD:CP_Elec_8x10"
FP_LED0805 = "LED_SMD:LED_0805_2012Metric"
FP_SMA = "Diode_SMD:D_SMA"
FP_SMC = "Diode_SMD:D_SMC"
FP_SOT23 = "Package_TO_SOT_SMD:SOT-23"
FP_SOT23_5 = "Package_TO_SOT_SMD:SOT-23-5"
FP_SOT23_6 = "Package_TO_SOT_SMD:SOT-23-6"
FP_FUSE1812 = "Fuse:Fuse_1812_4532Metric"
FP_L_5V = "Inductor_SMD:L_Sunlord_SWPA6045S"
FP_L_3V3 = "Inductor_SMD:L_Sunlord_SWPA4018S"
FP_L_CMC = "switchbot:L_TDK_ACT45B_1812_Horizontal"
FP_USBC = "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12"
FP_SW_TS = "Button_Switch_SMD:SW_Push_1P1T_XKB_TS-1187A"
FP_TB_6P_508 = "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-3-6-5.08_1x06_P5.08mm_Horizontal"
FP_TB_30A_HEAVY = "switchbot:TerminalBlock_Phoenix_MKDS-5-2-7.62_1x02_P7.62mm_Horizontal"
FP_TB_10P = "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1-10-3.81_1x10_P3.81mm_Horizontal"
FP_TB_6P_381 = "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1-6-3.81_1x06_P3.81mm_Horizontal"
FP_TB_3P = "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1-3-3.81_1x03_P3.81mm_Horizontal"
FP_TB_5P = "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-5-5.08_1x05_P5.08mm_Horizontal"
FP_HDR_1X2 = "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical"
FP_SOD323 = "Diode_SMD:D_SOD-323"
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
        props = [
            ["property", quote("Reference"), quote(ref), ["at", str(x), str(round(y - 2.54, 2)), "0"], ["effects", ["font", ["size", "1.27", "1.27"]]]],
            ["property", quote("Value"), quote(val), ["at", str(x), str(round(y + 2.54, 2)), "0"], ["effects", ["font", ["size", "1.27", "1.27"]]]],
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
            ["fields_autoplaced", "yes"],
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
        hide_val = [["hide", "yes"]] if pwr_name == "PWR_FLAG" else []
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
            ["property", quote("Value"), quote(pwr_name), ["at", str(x), str(round(y - 2.54, 2)), "0"], ["effects", ["font", ["size", "1.27", "1.27"]], *hide_val]],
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
                ["title", quote(f"SwitchBot v1.0 Rev B - {self.title}")],
                ["date", quote("2026-12-12")],
                ["rev", quote("B")],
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
    sb.add_text("SwitchBot v1.0 Rev B — Compact 100x100mm Smart Automotive PDM\nHierarchical KiCad 9 Schematic (Global Labels + Shared Power Rails)", 25.4, 20.32, size=2.5)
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
        sb.add_sym("Mechanical", "MountingHole", f"H{idx + 1}", "M3_NPTH", 162.56 + idx * 17.78, 165.1, fp="MountingHole:MountingHole_3.2mm_M3", in_bom=False)
    sb.write(HW_DIR / "switchbot.kicad_sch")


# ==============================================================================
# SHEET 2: POWER SUPPLY & USB-C (COLLAPSED 2-IC TREE)
# ==============================================================================
def build_power(cache: SymbolLibraryCache, cnt: GlobalCounter) -> None:
    sb = SheetBuilder(cache, cnt, "power.kicad_sch", SHEETS[0][2], "2", "Power Supply, Protection & USB-C")

    # --- 1. Main 100A M6 Battery Studs & Load Dump TVS ---
    sb.add_text("1. MAIN 12V BUS (M6 STUDS, EXT 100A FUSE) & 3kW LOAD-DUMP TVS", 25.4, 22.86)
    j1 = sb.add_sym("switchbot", "M6_Power_Stud", "J1", "M6_+12V_BATT", 35.56, 40.64, mpn="M6 Brass Stud")
    j2 = sb.add_sym("switchbot", "M6_Power_Stud", "J2", "M6_GND", 35.56, 60.96, mpn="M6 Brass Stud")
    j1x, j1y = j1.pin("1")
    sb.add_wire(j1x, j1y, j1x + 15.24, j1y)
    sb.add_pwr("+12V", j1x + 15.24, j1y - 2.54)
    sb.add_wire(j1x + 15.24, j1y, j1x + 15.24, j1y - 2.54)
    sb.add_pwr("PWR_FLAG", j1x + 10.16, j1y - 2.54)
    sb.add_wire(j1x + 10.16, j1y, j1x + 10.16, j1y - 2.54)

    j2x, j2y = j2.pin("1")
    sb.add_wire(j2x, j2y, j2x + 15.24, j2y)
    sb.add_pwr("GND", j2x + 15.24, j2y + 2.54)
    sb.add_wire(j2x + 15.24, j2y, j2x + 15.24, j2y + 2.54)
    sb.add_pwr("PWR_FLAG", j2x + 10.16, j2y + 2.54)
    sb.add_wire(j2x + 10.16, j2y, j2x + 10.16, j2y + 2.54)

    d1 = sb.add_sym("switchbot", "SMDJ24CA", "D1", "SMDJ24CA", 68.58, 50.8, rot=270, mpn="SMDJ24CA", lcsc="C284061")
    wire_pin_pwr(sb, d1, "1", "+12V", dy=-5.08)
    wire_pin_pwr(sb, d1, "2", "GND", dy=5.08)

    # --- 2. Logic Input Protection (F1 1.1A PTC -> D31 SS36C -> V_12V_LOGIC) ---
    sb.add_text("2. LOGIC RAIL PROTECTION (1.1A 33V PTC + SS36C 60V REV POL)", 96.52, 22.86)
    f1 = sb.add_sym("Device", "Polyfuse", "F1", "1.1A_PTC", 104.14, 40.64, rot=90, fp=FP_FUSE1812, mpn="1812L110/33MR")
    d31 = sb.add_sym("Diode", "SS36", "D31", "SS36", 121.92, 40.64, rot=180, fp=FP_SMC, mpn="SS36")
    wire_pin_pwr(sb, f1, "1", "+12V", dx=-5.08)
    sb.add_ortho(*f1.pin("2"), *d31.pin("2"))
    d31_kx, d31_ky = d31.pin("1")
    sb.add_wire(d31_kx, d31_ky, d31_kx + 20.32, d31_ky)
    sb.add_global_label("V_12V_LOGIC", d31_kx + 20.32, d31_ky, shape="output")
    sb.add_pwr("PWR_FLAG", d31_kx + 5.08, d31_ky - 2.54)
    sb.add_wire(d31_kx + 5.08, d31_ky, d31_kx + 5.08, d31_ky - 2.54)

    c1 = sb.add_sym("Device", "C_Polarized", "C1", "100uF_50V", 149.86, 55.88, fp=FP_CELEC, mpn="MVK50VC100M8*10_8.0TP")
    wire_pin_glbl(sb, c1, "1", "V_12V_LOGIC", dx=0, dy=-2.54, rot=90)
    wire_pin_pwr(sb, c1, "2", "GND", dy=2.54)

    c2 = sb.add_sym("Device", "C", "C2", "10uF_50V", 162.56, 55.88, fp=FP_C1206)
    wire_pin_glbl(sb, c2, "1", "V_12V_LOGIC", dx=0, dy=-2.54, rot=90)
    wire_pin_pwr(sb, c2, "2", "GND", dy=2.54)

    c3 = sb.add_sym("Device", "C", "C3", "100nF_50V", 175.26, 55.88, fp=FP_C0603)
    wire_pin_glbl(sb, c3, "1", "V_12V_LOGIC", dx=0, dy=-2.54, rot=90)
    wire_pin_pwr(sb, c3, "2", "GND", dy=2.54)

    # --- 3. Always-On 5V_SYS Buck (U2: LMR36520ADDAR + SWPA6045S100MT) ---
    sb.add_text("3. ALWAYS-ON 65V->5V BUCK (U2 LMR36520ADDAR -> V_5V_SYS FOR CAN & 3V3 BUCK)", 25.4, 83.82)
    u2 = sb.add_sym("switchbot", "LMR36520ADDAR", "U2", "LMR36520ADDAR", 66.04, 106.68, mpn="LMR36520ADDAR", lcsc="C2879422")
    wire_pin_glbl(sb, u2, "2", "V_12V_LOGIC", dx=-10.16, justify="right")
    c4 = sb.add_sym("Device", "C", "C4", "10uF_50V", 40.64, 106.68, fp=FP_C1206)
    wire_pin_glbl(sb, c4, "1", "V_12V_LOGIC", dx=0, dy=-2.54, rot=90)
    wire_pin_pwr(sb, c4, "2", "GND", dy=2.54)
    c5 = sb.add_sym("Device", "C", "C5", "100nF_50V", 48.26, 106.68, fp=FP_C0603)
    wire_pin_glbl(sb, c5, "1", "V_12V_LOGIC", dx=0, dy=-2.54, rot=90)
    wire_pin_pwr(sb, c5, "2", "GND", dy=2.54)

    r3 = sb.add_sym("Device", "R", "R3", "100k", 50.8, 121.92, rot=90, fp=FP_R0603)
    wire_pin_glbl(sb, r3, "1", "V_12V_LOGIC", dx=-5.08, justify="right")
    wire_pin_lbl(sb, r3, "2", "U2_EN", dx=2.54)
    wire_pin_lbl(sb, u2, "3", "U2_EN", dx=-2.54, justify="right")

    c7 = sb.add_sym("Device", "C", "C7", "1uF_16V", 45.72, 134.62, fp=FP_C0603)
    sb.add_ortho(*c7.pin("1"), *u2.pin("6"), h_first=False)
    wire_pin_pwr(sb, c7, "2", "GND", dy=2.54)

    wire_pin_pwr(sb, u2, "1", "GND", dy=5.08)
    wire_pin_pwr(sb, u2, "9", "GND", dy=5.08)
    wire_pin_nc(sb, u2, "4")

    l1 = sb.add_sym("Device", "L", "L1", "10uH_3.5A", 96.52, 104.14, rot=90, fp=FP_L_5V, mpn="SWPA6045S100MT")
    l1_1x, l1_1y = l1.pin("1")
    sb.add_ortho(*u2.pin("8"), l1_1x, l1_1y)
    c6 = sb.add_sym("Device", "C", "C6", "100nF_25V", 83.82, 96.52, rot=90, fp=FP_C0603)
    sb.add_ortho(*u2.pin("7"), *c6.pin("1"))
    sb.add_ortho(*c6.pin("2"), l1_1x, l1_1y)

    l1_2x, l1_2y = l1.pin("2")
    sb.add_wire(l1_2x, l1_2y, l1_2x + 20.32, l1_2y)
    sb.add_global_label("V_5V_SYS", l1_2x + 20.32, l1_2y, shape="output")
    sb.add_pwr("PWR_FLAG", l1_2x + 5.08, l1_2y - 2.54)
    sb.add_wire(l1_2x + 5.08, l1_2y, l1_2x + 5.08, l1_2y - 2.54)

    r1 = sb.add_sym("Device", "R", "R1", "100k_1%", 96.52, 119.38, fp=FP_R0603)
    r2 = sb.add_sym("Device", "R", "R2", "24k_1%", 96.52, 132.08, fp=FP_R0603)
    wire_pin_glbl(sb, r1, "1", "V_5V_SYS", dx=0, dy=-2.54, rot=90)
    sb.add_ortho(*r1.pin("2"), *r2.pin("1"))
    fb_x, fb_y = r1.pin("2")
    sb.add_wire(*u2.pin("5"), 83.82, u2.pin("5")[1])
    sb.add_ortho(83.82, u2.pin("5")[1], fb_x, fb_y, h_first=False)
    sb.add_label("U2_FB", fb_x, fb_y)
    wire_pin_pwr(sb, r2, "2", "GND", dy=2.54)

    c8 = sb.add_sym("Device", "C", "C8", "22uF_16V", 111.76, 119.38, fp=FP_C0805)
    wire_pin_glbl(sb, c8, "1", "V_5V_SYS", dx=0, dy=-2.54, rot=90)
    wire_pin_pwr(sb, c8, "2", "GND", dy=2.54)
    c9 = sb.add_sym("Device", "C", "C9", "22uF_16V", 121.92, 119.38, fp=FP_C0805)
    wire_pin_glbl(sb, c9, "1", "V_5V_SYS", dx=0, dy=-2.54, rot=90)
    wire_pin_pwr(sb, c9, "2", "GND", dy=2.54)

    # --- 4. Switched 5V_AUX Load Switch (AO3401A + AO3400A Driver) ---
    sb.add_text("4. SWITCHED 5V_AUX LOAD SWITCH (Q7 AO3401A + Q6 AO3400A, EN=LED_5V_EN)", 152.4, 83.82)
    q7 = sb.add_sym("Transistor_FET", "AO3401A", "Q7", "AO3401A", 185.42, 106.68, fp=FP_SOT23, mpn="AO3401A")
    wire_pin_glbl(sb, q7, "2", "V_5V_SYS", dx=0, dy=-5.08, rot=90, shape="input")
    q7_dx, q7_dy = q7.pin("3")
    sb.add_wire(q7_dx, q7_dy, q7_dx + 17.78, q7_dy)
    sb.add_global_label("V_5V_AUX", q7_dx + 17.78, q7_dy, shape="output")
    sb.add_pwr("PWR_FLAG", q7_dx + 5.08, q7_dy - 2.54)
    sb.add_wire(q7_dx + 5.08, q7_dy, q7_dx + 5.08, q7_dy - 2.54)

    r_q7pu = sb.add_sym("Device", "R", cnt.next("R"), "100k", 167.64, 99.06, fp=FP_R0603)
    wire_pin_glbl(sb, r_q7pu, "1", "V_5V_SYS", dx=0, dy=-2.54, rot=90, shape="input")
    sb.add_ortho(*r_q7pu.pin("2"), *q7.pin("1"))

    q6 = sb.add_sym("Transistor_FET", "AO3400A", "Q6", "AO3400A", 167.64, 121.92, fp=FP_SOT23, mpn="AO3400A")
    sb.add_ortho(*q6.pin("3"), *r_q7pu.pin("2"))
    wire_pin_pwr(sb, q6, "2", "GND", dy=2.54)
    wire_pin_glbl(sb, q6, "1", "LED_5V_EN", dx=-7.62, shape="input", justify="right")

    c11 = sb.add_sym("Device", "C", "C11", "10uF_16V", 208.28, 121.92, fp=FP_C0805)
    wire_pin_glbl(sb, c11, "1", "V_5V_AUX", dx=0, dy=-2.54, rot=90)
    wire_pin_pwr(sb, c11, "2", "GND", dy=2.54)

    # --- 5. Dual SS34 OR-ing + SY8089AAAC 55uA 3.3V Sync Buck -> +3V3 ---
    sb.add_text("5. 5V_SYS / USB_VBUS SS34 OR-ING & SY8089AAAC 55uA 3.3V SYNC BUCK -> +3V3", 25.4, 154.94)
    d_or1 = sb.add_sym("Diode", "SS34", "D36", "SS34", 152.4, 175.26, rot=180, fp=FP_SMA, mpn="SS34")
    wire_pin_glbl(sb, d_or1, "2", "V_5V_SYS", dx=-5.08, shape="input", justify="right")
    d_or2 = sb.add_sym("Diode", "SS34", "D37", "SS34", 152.4, 187.96, rot=180, fp=FP_SMA, mpn="SS34")
    wire_pin_pwr(sb, d_or2, "2", "VBUS", dx=-5.08, dy=0)

    or_x = 165.1
    or_y = 175.26
    sb.add_ortho(*d_or1.pin("1"), or_x, or_y)
    sb.add_ortho(*d_or2.pin("1"), or_x, or_y)
    sb.add_wire(or_x, or_y, or_x + 12.7, or_y)
    sb.add_label("V_5V_OR", or_x + 12.7, or_y)
    sb.add_pwr("PWR_FLAG", or_x + 2.54, or_y - 2.54)
    sb.add_wire(or_x + 2.54, or_y, or_x + 2.54, or_y - 2.54)

    c12 = sb.add_sym("Device", "C", "C12", "10uF_16V", 177.8, 193.04, fp=FP_C0805)
    wire_pin_lbl(sb, c12, "1", "V_5V_OR", dx=0, dy=-2.54, rot=90)
    wire_pin_pwr(sb, c12, "2", "GND", dy=2.54)

    u3 = sb.add_sym("switchbot", "SY8089AAAC", "U3", "SY8089AAAC", 205.74, 182.88, mpn="SY8089AAAC", lcsc="C78988")
    wire_pin_lbl(sb, u3, "4", "V_5V_OR", dx=-5.08, justify="right")
    sb.add_ortho(*u3.pin("1"), *u3.pin("4"), h_first=False)
    wire_pin_pwr(sb, u3, "2", "GND", dy=2.54)

    l2 = sb.add_sym("Device", "L", "L2", "2.2uH_3.2A", 228.6, 177.8, rot=90, fp=FP_L_3V3, mpn="SWPA4018S2R2MT")
    sb.add_ortho(*u3.pin("3"), *l2.pin("1"))
    l2_2x, l2_2y = l2.pin("2")
    sb.add_wire(l2_2x, l2_2y, l2_2x + 17.78, l2_2y)
    sb.add_pwr("+3V3", l2_2x + 17.78, l2_2y - 2.54)
    sb.add_wire(l2_2x + 17.78, l2_2y, l2_2x + 17.78, l2_2y - 2.54)
    sb.add_pwr("PWR_FLAG", l2_2x + 5.08, l2_2y - 2.54)
    sb.add_wire(l2_2x + 5.08, l2_2y, l2_2x + 5.08, l2_2y - 2.54)

    # Feedback 100k / 22k -> 0.6V * (1 + 100/22) = 3.327V
    r4 = sb.add_sym("Device", "R", "R4", "100k_1%", 228.6, 193.04, fp=FP_R0603)
    r5 = sb.add_sym("Device", "R", "R5", "22k_1%", 228.6, 205.74, fp=FP_R0603)
    wire_pin_pwr(sb, r4, "1", "+3V3", dy=-2.54)
    sb.add_ortho(*r4.pin("2"), *r5.pin("1"))
    wire_pin_pwr(sb, r5, "2", "GND", dy=2.54)
    fb3_x, fb3_y = r4.pin("2")
    sb.add_wire(*u3.pin("5"), 215.9, u3.pin("5")[1])
    sb.add_ortho(215.9, u3.pin("5")[1], fb3_x, fb3_y, h_first=False)
    sb.add_label("U3_FB", fb3_x, fb3_y)

    c13 = sb.add_sym("Device", "C", "C13", "22uF_16V", 246.38, 193.04, fp=FP_C0805)
    wire_pin_pwr(sb, c13, "1", "+3V3", dy=-2.54)
    wire_pin_pwr(sb, c13, "2", "GND", dy=2.54)
    c14 = sb.add_sym("Device", "C", "C14", "100nF_16V", 256.54, 193.04, fp=FP_C0603)
    wire_pin_pwr(sb, c14, "1", "+3V3", dy=-2.54)
    wire_pin_pwr(sb, c14, "2", "GND", dy=2.54)

    # Power LED (LED29)
    r11 = sb.add_sym("Device", "R", "R11", "1k", 269.24, 180.34, fp=FP_R0603)
    led29 = sb.add_sym("Device", "LED", "LED29", "PWR_GREEN", 269.24, 193.04, rot=90, fp=FP_LED0805, mpn="KT-0805G")
    wire_pin_pwr(sb, r11, "1", "+3V3", dy=-2.54)
    sb.add_ortho(*r11.pin("2"), *led29.pin("2"))
    wire_pin_pwr(sb, led29, "1", "GND", dy=2.54)

    # --- 6. SMD USB-C Bench Flashing (TYPE-C-31-M-12) + USBLC6 ESD ---
    sb.add_text("6. SMD USB-C BENCH FLASHING (TYPE-C-31-M-12) & USBLC6 ESD", 25.4, 160.02)
    j16 = sb.add_sym("Connector", "USB_C_Receptacle_USB2.0_16P", "J16", "TYPE-C-31-M-12", 43.18, 193.04, fp=FP_USBC, mpn="TYPE-C-31-M-12")
    wire_pin_pwr(sb, j16, "S1", "GND", dy=5.08)
    wire_pin_pwr(sb, j16, "A1", "GND", dy=5.08)
    wire_pin_pwr(sb, j16, "A4", "VBUS", dx=5.08, dy=0)
    sb.add_pwr("PWR_FLAG", j16.pin("A4")[0] + 5.08, j16.pin("A4")[1] - 2.54)
    sb.add_wire(j16.pin("A4")[0] + 5.08, j16.pin("A4")[1], j16.pin("A4")[0] + 5.08, j16.pin("A4")[1] - 2.54)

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
    wire_pin_pwr(sb, d14, "5", "VBUS", dy=-5.08)
    wire_pin_glbl(sb, d14, "6", "USB_DP", dx=7.62)
    wire_pin_glbl(sb, d14, "4", "USB_DM", dx=7.62)
    wire_pin_nc(sb, j16, "A8")
    wire_pin_nc(sb, j16, "B8")

    # --- 7. VBATT_SENSE & TEMP_SENSE ---
    sb.add_text("7. BATTERY VOLTAGE & POWER STAGE NTC TEMP SENSORS", 279.4, 22.86)
    r8 = sb.add_sym("Device", "R", "R8", "47k_1%", 292.1, 40.64, fp=FP_R0603)
    r9 = sb.add_sym("Device", "R", "R9", "10k_1%", 292.1, 55.88, fp=FP_R0603)
    wire_pin_glbl(sb, r8, "1", "V_12V_LOGIC", dx=0, dy=-2.54, rot=90)
    sb.add_ortho(*r8.pin("2"), *r9.pin("1"))
    vx, vy = r8.pin("2")
    sb.add_wire(vx, vy, vx + 40.64, vy)
    sb.add_global_label("VBATT_SENSE", vx + 40.64, vy, shape="output")
    wire_pin_pwr(sb, r9, "2", "GND", dy=2.54)
    c22 = sb.add_sym("Device", "C", "C22", "100nF", 302.26, 55.88, fp=FP_C0603)
    sb.add_ortho(*c22.pin("1"), vx + 10.16, vy)
    wire_pin_pwr(sb, c22, "2", "GND", dy=2.54)
    d16 = sb.add_sym("Diode", "BAV99", "D16", "BAV99", 322.58, 55.88, rot=90, fp=FP_SOT23, mpn="BAV99,215")
    wire_pin_pwr(sb, d16, "2", "+3V3", dy=-2.54)
    wire_pin_pwr(sb, d16, "1", "GND", dy=2.54)
    sb.add_wire(*d16.pin("3"), d16.pin("3")[0], vy)

    r10 = sb.add_sym("Device", "R", "R10", "10k_1%", 355.6, 40.64, fp=FP_R0603)
    rt1 = sb.add_sym("Device", "Thermistor_NTC", "RT1", "10k_NTC", 355.6, 55.88, fp=FP_R0805, mpn="NCP21XV103J03RA")
    wire_pin_pwr(sb, r10, "1", "+3V3", dy=-2.54)
    sb.add_ortho(*r10.pin("2"), *rt1.pin("1"))
    tx, ty = r10.pin("2")
    sb.add_wire(tx, ty, tx + 15.24, ty)
    sb.add_global_label("TEMP_SENSE", tx + 15.24, ty, shape="output")
    wire_pin_pwr(sb, rt1, "2", "GND", dy=2.54)
    c23 = sb.add_sym("Device", "C", "C23", "100nF", 365.76, 55.88, fp=FP_C0603)
    sb.add_ortho(*c23.pin("1"), tx + 10.16, ty)
    wire_pin_pwr(sb, c23, "2", "GND", dy=2.54)

    sb.write(HW_DIR / "power.kicad_sch")


# ==============================================================================
# SHEET 3: MCU, ANALOG MUXES & DUAL 74HC595 SHIFT REGISTERS
# ==============================================================================
def build_mcu(cache: SymbolLibraryCache, cnt: GlobalCounter) -> None:
    sb = SheetBuilder(cache, cnt, "mcu_and_io.kicad_sch", SHEETS[1][2], "3", "ESP32-S3 MCU, Analog MUXes & Shift Registers")

    # --- 1. ESP32-S3-WROOM-1-N8 ---
    sb.add_text("1. ESP32-S3-WROOM-1-N8 (ZERO ADC2, ZERO STRAPPING CONFLICTS, CAN_TX=IO48)", 25.4, 17.78)
    u1 = sb.add_sym("RF_Module", "ESP32-S3-WROOM-1", "U1", "ESP32-S3-WROOM-1-N8", 104.14, 114.3, mpn="ESP32-S3-WROOM-1-N8", lcsc="C2913198")

    wire_pin_pwr(sb, u1, "2", "+3V3", dx=0, dy=-5.08)
    wire_pin_pwr(sb, u1, "1", "GND", dx=0, dy=5.08)

    for cx, cval, cfp in [(43.18, "10uF_16V", FP_C0805), (53.34, "100nF", FP_C0603), (63.5, "100nF", FP_C0603)]:
        c = sb.add_sym("Device", "C", cnt.next("C"), cval, cx, 50.8, fp=cfp)
        wire_pin_pwr(sb, c, "1", "+3V3", dy=-2.54)
        wire_pin_pwr(sb, c, "2", "GND", dy=2.54)

    r_en = sb.add_sym("Device", "R", cnt.next("R"), "10k", 58.42, 71.12, fp=FP_R0603)
    wire_pin_pwr(sb, r_en, "1", "+3V3", dy=-2.54)
    c_en = sb.add_sym("Device", "C", cnt.next("C"), "1uF", 58.42, 83.82, fp=FP_C0603)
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
    sb.add_ortho(*u1.pin("27"), *r_boot.pin("2"))
    sb.add_ortho(*sw_boot.pin("2"), *r_boot.pin("2"))

    # Rev B Pin Map: shared MUX_S0/SR_DATA (IO10) + MUX_S1/SR_CLK (IO11), dedicated SR_LATCH (IO8) & SR_OE_N (IO44)
    pin_map = [
        ("39", "MUX1_COM", True, "input"),
        ("38", "MUX2_COM", True, "input"),
        ("15", "RGBW_IS", False, "input"),
        ("4",  "VBATT_SENSE", False, "input"),
        ("5",  "TEMP_SENSE", False, "input"),
        ("6",  "IGN_SENSE", False, "input"),
        ("7",  "INPUT_WAKE_N", False, "input"),
        ("12", "SR_LATCH", True, "output"),
        ("17", "CAN_RX", False, "input"),
        ("18", "MUX_S0", True, "output"),
        ("19", "MUX_S1", True, "output"),
        ("20", "MUX_S2", True, "output"),
        ("21", "OUT1_IN", False, "output"),
        ("22", "OUT2_IN", False, "output"),
        ("8",  "OUT3_IN", False, "output"),
        ("9",  "OUT4_IN", False, "output"),
        ("10", "OUT5_IN", False, "output"),
        ("11", "OUT6_IN", False, "output"),
        ("13", "USB_DM", False, "bidirectional"),
        ("14", "USB_DP", False, "bidirectional"),
        ("23", "OUT7_IN", False, "output"),
        ("31", "OUT8_IN", False, "output"),
        ("32", "RGBW_R_PWM", False, "output"),
        ("33", "RGBW_G_PWM", False, "output"),
        ("34", "RGBW_B_PWM", False, "output"),
        ("35", "RGBW_W_PWM", False, "output"),
        ("37", "ADDR_LED2_DATA", False, "output"),
        ("36", "SR_OE_N", True, "output"),
        ("24", "ADDR_LED1_DATA", False, "output"),
        ("25", "CAN_TX", False, "output"),
    ]
    for pnum, sig, is_local, shape in pin_map:
        px, py = u1.pin(pnum)
        dx = -10.16 if px < u1.x else 10.16
        j = "right" if dx < 0 else "left"
        if is_local:
            wire_pin_lbl(sb, u1, pnum, sig, dx=dx, dy=0, rot=0, justify=j)
        else:
            wire_pin_glbl(sb, u1, pnum, sig, dx=dx, dy=0, rot=0, shape=shape, justify=j)

    # Unused / Reserved strapping / Octal flash-PSRAM NC pins
    for pnum in ["16", "26", "28", "29", "30"]:
        wire_pin_nc(sb, u1, pnum)

    # Boot-state pull-ups/downs: SR_OE_N PU (High-Z until firmware loads shifts), SR_LATCH PD, ADDR_LED PD
    for idx, (sig, is_local, rval, to_pwr) in enumerate([
        ("SR_OE_N", True, "10k", "+3V3"),
        ("SR_LATCH", True, "10k", "GND"),
        ("ADDR_LED1_DATA", False, "10k", "GND"),
        ("ADDR_LED2_DATA", False, "10k", "GND"),
    ]):
        rx = 180.34 + idx * 17.78
        r = sb.add_sym("Device", "R", cnt.next("R"), rval, rx, 35.56, fp=FP_R0603)
        if to_pwr == "+3V3":
            wire_pin_pwr(sb, r, "1", "+3V3", dy=-2.54)
            if is_local:
                wire_pin_lbl(sb, r, "2", sig, dx=0, dy=2.54, rot=90, justify="right")
            else:
                wire_pin_glbl(sb, r, "2", sig, dx=0, dy=2.54, rot=90, justify="right")
        else:
            if is_local:
                wire_pin_lbl(sb, r, "1", sig, dx=0, dy=-2.54, rot=90)
            else:
                wire_pin_glbl(sb, r, "1", sig, dx=0, dy=-2.54, rot=90)
            wire_pin_pwr(sb, r, "2", "GND", dy=2.54)

    # --- 2. Dual 8-Ch Analog MUXes (U15: Inputs, U16: Current Sense) ---
    sb.add_text("2. ANALOG MULTIPLEXERS (U15: 8x INPUTS -> IO1, U16: 8x IS SENSE -> IO2)", 187.96, 58.42)
    for ref, mx, my, com_sig, ch_prefix in [
        ("U15", 238.76, 93.98, "MUX1_COM", "AIN_"),
        ("U16", 238.76, 152.4, "MUX2_COM", "IS_"),
    ]:
        mux = sb.add_sym("switchbot", "CD74HC4051M96", ref, "CD74HC4051M96", mx, my, mpn="CD74HC4051M96", lcsc="C132065")
        wire_pin_pwr(sb, mux, "16", "+3V3", dy=-2.54)
        wire_pin_pwr(sb, mux, "8", "GND", dy=2.54)
        wire_pin_pwr(sb, mux, "7", "GND", dy=2.54)
        wire_pin_pwr(sb, mux, "6", "GND", dx=-5.08, dy=0)
        wire_pin_lbl(sb, mux, "11", "MUX_S0", dx=-7.62, justify="right")
        wire_pin_lbl(sb, mux, "10", "MUX_S1", dx=-7.62, justify="right")
        wire_pin_lbl(sb, mux, "9",  "MUX_S2", dx=-7.62, justify="right")
        wire_pin_lbl(sb, mux, "3",  com_sig, dx=-7.62, justify="right")
        c_mux = sb.add_sym("Device", "C", cnt.next("C"), "100nF", mx - 25.4, my + 17.78, fp=FP_C0603)
        wire_pin_pwr(sb, c_mux, "1", "+3V3", dy=-2.54)
        wire_pin_pwr(sb, c_mux, "2", "GND", dy=2.54)

        for ch_i, pnum in enumerate(["13", "14", "15", "12", "1", "5", "2", "4"], start=1):
            wire_pin_glbl(sb, mux, pnum, f"{ch_prefix}{ch_i}", dx=7.62, shape="input")

    # --- 3. Dual 74HC595 Shift Registers (U18: Sys LEDs + Controls, U17: FLT_1-8_RED) ---
    sb.add_text("3. DUAL 74HC595 SHIFT REGISTERS (U18: SYS LEDS+CTRL, U17: 8x FAULT LEDS)", 287.02, 17.78)
    u18 = sb.add_sym("74xx", "74HC595", "U18", "74HC595", 325.12, 66.04, fp=FP_SOIC16, mpn="74HC595D,118")
    wire_pin_pwr(sb, u18, "16", "+3V3", dy=-2.54)
    wire_pin_pwr(sb, u18, "8", "GND", dy=2.54)
    wire_pin_pwr(sb, u18, "10", "+3V3", dx=-5.08, dy=0)  # ~SRCLR = +3V3
    wire_pin_lbl(sb, u18, "14", "MUX_S0", dx=-7.62, justify="right")    # SER <- IO10
    wire_pin_lbl(sb, u18, "11", "MUX_S1", dx=-7.62, justify="right")    # SRCLK <- IO11
    wire_pin_lbl(sb, u18, "12", "SR_LATCH", dx=-7.62, justify="right")  # RCLK <- IO8
    wire_pin_lbl(sb, u18, "13", "SR_OE_N", dx=-7.62, justify="right")   # ~OE <- IO44
    wire_pin_lbl(sb, u18, "9",  "SR_CHAIN", dx=5.08, justify="left")    # QH' -> U17 SER

    c_u18 = sb.add_sym("Device", "C", cnt.next("C"), "100nF", 294.64, 43.18, fp=FP_C0603)
    wire_pin_pwr(sb, c_u18, "1", "+3V3", dy=-2.54)
    wire_pin_pwr(sb, c_u18, "2", "GND", dy=2.54)

    sys_leds = [
        ("15", "SYS_CAN_GRN", "KT-0805G"),
        ("1",  "SYS_BLE_BLU", "KT-0805Y"),
        ("2",  "SYS_FLT_RED", "NCD0805R1"),
        ("3",  "SYS_HB_GRN",  "KT-0805G"),
    ]
    for idx, (pnum, lname, lmpn) in enumerate(sys_leds):
        px, py = u18.pin(pnum)
        r = sb.add_sym("Device", "R", cnt.next("R"), "1k", px + 15.24, py, rot=90, fp=FP_R0603)
        led = sb.add_sym("Device", "LED", cnt.next("LED"), lname, px + 30.48, py, fp=FP_LED0805, mpn=lmpn)
        sb.add_ortho(px, py, *r.pin("1"))
        sb.add_ortho(*r.pin("2"), *led.pin("1"))
        wire_pin_pwr(sb, led, "2", "+3V3", dx=5.08, dy=0)

    ctrl_pins = [
        ("4", "CAN_STB", "+3V3", 12.7, -12.7),
        ("5", "PROFET_DEN", "GND", 15.24, 15.24),
        ("6", "LED_5V_EN", "GND", 22.86, 20.32),
        ("7", "RGBW_EN", "GND", 30.48, 25.4),
    ]
    for pnum, sig, pull, rx_off, ry_off in ctrl_pins:
        px, py = u18.pin(pnum)
        r = sb.add_sym("Device", "R", cnt.next("R"), "10k", px + rx_off, py + ry_off, fp=FP_R0603)
        if ry_off < 0:
            sb.add_ortho(*r.pin("2"), px + rx_off, py)
            wire_pin_pwr(sb, r, "1", pull, dy=-2.54)
        else:
            sb.add_ortho(*r.pin("1"), px + rx_off, py)
            wire_pin_pwr(sb, r, "2", pull, dy=2.54)
        if sig == "PROFET_DEN":
            sb.add_wire(px, py, px + rx_off, py)
            r_den = sb.add_sym("Device", "R", "R125", "1.2k_1%", px + 25.4, py, rot=90, fp=FP_R0603)
            sb.add_ortho(px + rx_off, py, *r_den.pin("1"))
            sb.add_wire(*r_den.pin("2"), px + 43.18, py)
            sb.add_global_label(sig, px + 43.18, py, shape="output")
        else:
            sb.add_wire(px, py, px + 43.18, py)
            sb.add_global_label(sig, px + 43.18, py, shape="output")

    # U17: 8x Channel Fault LEDs (FLT_1..8_RED)
    u17 = sb.add_sym("74xx", "74HC595", "U17", "74HC595", 325.12, 177.8, fp=FP_SOIC16, mpn="74HC595D,118")
    wire_pin_pwr(sb, u17, "16", "+3V3", dy=-2.54)
    wire_pin_pwr(sb, u17, "8", "GND", dy=2.54)
    wire_pin_pwr(sb, u17, "10", "+3V3", dx=-5.08, dy=0)
    wire_pin_lbl(sb, u17, "14", "SR_CHAIN", dx=-7.62, justify="right")
    wire_pin_lbl(sb, u17, "11", "MUX_S1", dx=-7.62, justify="right")
    wire_pin_lbl(sb, u17, "12", "SR_LATCH", dx=-7.62, justify="right")
    wire_pin_lbl(sb, u17, "13", "SR_OE_N", dx=-7.62, justify="right")
    wire_pin_nc(sb, u17, "9")

    c_u17 = sb.add_sym("Device", "C", cnt.next("C"), "100nF", 294.64, 154.94, fp=FP_C0603)
    wire_pin_pwr(sb, c_u17, "1", "+3V3", dy=-2.54)
    wire_pin_pwr(sb, c_u17, "2", "GND", dy=2.54)

    for i, pnum in enumerate(["15", "1", "2", "3", "4", "5", "6", "7"], start=1):
        px, py = u17.pin(pnum)
        r = sb.add_sym("Device", "R", cnt.next("R"), "1k", px + 15.24, py, rot=90, fp=FP_R0603)
        led = sb.add_sym("Device", "LED", cnt.next("LED"), f"FLT_{i}_RED", px + 30.48, py, fp=FP_LED0805, mpn="NCD0805R1")
        sb.add_ortho(px, py, *r.pin("1"))
        sb.add_ortho(*r.pin("2"), *led.pin("1"))
        wire_pin_pwr(sb, led, "2", "+3V3", dx=5.08, dy=0)

    sb.write(HW_DIR / "mcu_and_io.kicad_sch")


# ==============================================================================
# SHEET 4: 8-CH PROFET OUTPUTS (SINGLE-WIRE +12V OUT TERMINALS)
# ==============================================================================
def build_outputs(cache: SymbolLibraryCache, cnt: GlobalCounter) -> None:
    sb = SheetBuilder(cache, cnt, "outputs_profet.kicad_sch", SHEETS[2][2], "4", "8-Channel PROFET High-Side Outputs")
    sb.add_text("8-CH SOLID-STATE OUTPUTS: CH1-CH6 BTS7004-1EPP (15A), CH7-CH8 BTS50015-1TAD (30A)", 25.4, 15.24)

    sb.add_text("SHARED PROFET GROUND REV-POL PROTECTION", 25.4, 241.3, size=1.5)
    r_gnd = sb.add_sym("Device", "R", cnt.next("R"), "150", 40.64, 259.08, fp=FP_R0805)
    d38 = sb.add_sym("Diode", "SS36", "D38", "SS36", 55.88, 259.08, rot=90, fp=FP_SMC, mpn="SS36")
    wire_pin_glbl(sb, r_gnd, "1", "PROFET_GND", dx=0, dy=-2.54, rot=90)
    wire_pin_pwr(sb, r_gnd, "2", "GND", dy=2.54)
    wire_pin_glbl(sb, d38, "2", "PROFET_GND", dx=0, dy=-2.54, rot=90)
    wire_pin_pwr(sb, d38, "1", "GND", dy=2.54)
    sb.add_pwr("PWR_FLAG", 30.48, 254.0)
    sb.add_global_label("PROFET_GND", 30.48, 254.0)

    # Consolidated Single-Wire +12V OUT Terminal Blocks (rotated 180 deg on top PCB edge -> pins read L-to-R as 6..1 and 2..1)
    j3 = sb.add_sym("Connector", "Screw_Terminal_01x06", "J3", "OUT_CH1_6_15A", 355.6, 86.36, fp=FP_TB_6P_508, mpn="MKDS-3-6-5.08")
    j4 = sb.add_sym("Connector", "Screw_Terminal_01x02", "J4", "OUT_CH7_8_30A", 355.6, 177.8, fp=FP_TB_30A_HEAVY, mpn="MKDS 5/ 2-7,62 (1868076)")
    for ch in range(1, 7):
        wire_pin_lbl(sb, j3, str(7 - ch), f"OUT_{ch}", dx=-7.62, justify="right")
    wire_pin_lbl(sb, j4, "2", "OUT_7", dx=-7.62, justify="right")
    wire_pin_lbl(sb, j4, "1", "OUT_8", dx=-7.62, justify="right")

    for ch in range(1, 9):
        col = (ch - 1) // 4
        row = (ch - 1) % 4
        bx = 50.8 + col * 147.32
        by = 45.72 + row * 50.8
        is_heavy = ch >= 7
        uref = f"U{5 + ch}"       # U6..U13
        clamp_ref = f"D{18 + ch}" # D19..D26

        if not is_heavy:
            u = sb.add_sym("Power_Management", "BTS7004-1EPP", uref, "BTS7004-1EPP", bx + 33.02, by, fp="Package_SO:Infineon_PG-TSDSO-14-22", mpn="BTS7004-1EPP")
            wire_pin_pwr(sb, u, "15", "+12V", dy=-2.54)
            wire_pin_glbl(sb, u, "1", "PROFET_GND", dx=0, dy=2.54, rot=90)
            wire_pin_glbl(sb, u, "3", "PROFET_DEN", dx=-7.62, shape="input", justify="right")
            out_pins = ["8", "9", "10", "12", "13", "14"]
            in_pin, is_pin = "2", "4"
        else:
            u = sb.add_sym("switchbot", "BTS50015-1TAD", uref, "BTS50015-1TAD", bx + 33.02, by, mpn="BTS500151TADATMA2")
            wire_pin_pwr(sb, u, "4", "+12V", dy=-2.54)
            wire_pin_glbl(sb, u, "1", "PROFET_GND", dx=0, dy=2.54, rot=90)
            out_pins = ["5", "6", "7"]
            in_pin, is_pin = "2", "3"

        r_in = sb.add_sym("Device", "R", cnt.next("R"), "1k", bx + 12.7, by - 2.54, rot=90, fp=FP_R0603)
        sb.add_ortho(*r_in.pin("2"), *u.pin(in_pin))
        wire_pin_glbl(sb, r_in, "1", f"OUT{ch}_IN", dx=-5.08, shape="input", justify="right")

        isx, isy = u.pin(is_pin)
        sb.add_wire(isx, isy, isx - 10.16, isy)
        r_sense = sb.add_sym("Device", "R", cnt.next("R"), "1.2k_1%", isx - 10.16, isy + 10.16, fp=FP_R0603)
        sb.add_ortho(isx - 10.16, isy, *r_sense.pin("1"))
        wire_pin_pwr(sb, r_sense, "2", "GND", dy=2.54)

        r_rc = sb.add_sym("Device", "R", cnt.next("R"), "1k", isx - 20.32, isy + 5.08, rot=90, fp=FP_R0603)
        sb.add_ortho(isx - 10.16, isy, *r_rc.pin("2"))
        r1x, r1y = r_rc.pin("1")
        sb.add_wire(r1x, r1y, r1x - 20.32, r1y)
        sb.add_global_label(f"IS_{ch}", r1x - 20.32, r1y, shape="output", justify="right")

        c_is = sb.add_sym("Device", "C", cnt.next("C"), "10nF", r1x - 5.08, r1y + 10.16, fp=FP_C0603)
        sb.add_ortho(*c_is.pin("1"), r1x - 5.08, r1y)
        wire_pin_pwr(sb, c_is, "2", "GND", dy=2.54)

        cl = sb.add_sym("Diode", "BAV99", clamp_ref, "BAV99", r1x - 15.24, r1y + 12.7, rot=90, fp=FP_SOT23, mpn="BAV99,215")
        wire_pin_pwr(sb, cl, "2", "+3V3", dy=-2.54)
        wire_pin_pwr(sb, cl, "1", "GND", dy=2.54)
        sb.add_wire(*cl.pin("3"), cl.pin("3")[0], r1y)

        ox, oy = u.pin(out_pins[0])
        for op in out_pins[1:]:
            sb.add_ortho(ox, oy, *u.pin(op))
        sb.add_wire(ox, oy, bx + 68.58, oy)
        sb.add_label(f"OUT_{ch}", bx + 68.58, oy)

        # HW-Truth Green ON LED (0603 10k resistor to match Basic BOM consolidation)
        r_on = sb.add_sym("Device", "R", cnt.next("R"), "10k", bx + 53.34, by + 10.16, fp=FP_R0603)
        led_on = sb.add_sym("Device", "LED", cnt.next("LED"), f"OUT{ch}_ON_GRN", bx + 63.5, by + 12.7, rot=90, fp=FP_LED0805, mpn="KT-0805G")
        d_prot = sb.add_sym("Diode", "1N4148WS", f"D{47 + ch}", "1N4148WS", bx + 73.66, by + 12.7, rot=270, fp=FP_SOD323, mpn="1N4148WS")
        sb.add_ortho(*r_on.pin("1"), bx + 53.34, oy)
        sb.add_ortho(*r_on.pin("2"), *led_on.pin("2"))
        sb.add_ortho(led_on.pin("2")[0], led_on.pin("2")[1], *d_prot.pin("1"), h_first=True)
        wire_pin_pwr(sb, led_on, "1", "GND", dy=2.54)
        wire_pin_pwr(sb, d_prot, "2", "GND", dy=2.54)

    sb.write(HW_DIR / "outputs_profet.kicad_sch")


# ==============================================================================
# SHEET 5: 8-CH UNIVERSAL INPUTS & MICROPOWER MCP6541 WAKE
# ==============================================================================
def build_inputs(cache: SymbolLibraryCache, cnt: GlobalCounter) -> None:
    sb = SheetBuilder(cache, cnt, "inputs_universal.kicad_sch", SHEETS[3][2], "5", "8-Channel Universal 4-State Inputs & Micropower Wake")
    sb.add_text("8-CH UNIVERSAL INPUTS (OPEN / GND KAC-001 / +5V / +12V) + 1N4148WS DIODE-OR + MCP6541 WAKE", 25.4, 15.24)

    j11 = sb.add_sym("Connector", "Screw_Terminal_01x10", "J11", "INPUTS_KAC001_IGN", 35.56, 139.7, rot=180, fp=FP_TB_10P, mpn="MKDS-1-10-3.81")
    wire_pin_pwr(sb, j11, "10", "GND", dx=5.08, dy=0)
    wire_pin_lbl(sb, j11, "9", "IGN_TERM", dx=7.62)

    for ch in range(1, 9):
        row = (ch - 1) % 4
        col = (ch - 1) // 4
        bx = 96.52 + col * 147.32
        by = 38.1 + row * 50.8
        tvs_ref = f"D{2 + ch}"  # D3..D10

        wire_pin_lbl(sb, j11, str(ch), f"IN_TERM_{ch}", dx=7.62)

        tvs = sb.add_sym("Diode", "SMAJ24CA", tvs_ref, "SMAJ24CA", bx, by + 12.7, rot=270, fp=FP_SMA, mpn="SMAJ24CA")
        wire_pin_lbl(sb, tvs, "1", f"IN_TERM_{ch}", dx=0, dy=-5.08, rot=90)
        wire_pin_pwr(sb, tvs, "2", "GND", dy=2.54)

        r_ser = sb.add_sym("Device", "R", cnt.next("R"), "33k_1%", bx + 17.78, by, rot=90, fp=FP_R0603)
        sb.add_ortho(*r_ser.pin("1"), *tvs.pin("1"))

        node_x, node_y = round(r_ser.pin("2")[0] + 12.7, 2), round(r_ser.pin("2")[1], 2)
        sb.add_wire(*r_ser.pin("2"), node_x + 35.56, node_y)
        sb.add_global_label(f"AIN_{ch}", node_x + 35.56, node_y, shape="output")

        r_pu = sb.add_sym("Device", "R", cnt.next("R"), "22k_1%", node_x, node_y - 10.16, fp=FP_R0603)
        wire_pin_pwr(sb, r_pu, "1", "+3V3", dy=-2.54)
        sb.add_ortho(*r_pu.pin("2"), node_x, node_y)

        r_pd = sb.add_sym("Device", "R", cnt.next("R"), "22k_1%", node_x, node_y + 12.7, fp=FP_R0603)
        sb.add_ortho(*r_pd.pin("1"), node_x, node_y)
        wire_pin_pwr(sb, r_pd, "2", "GND", dy=2.54)

        c_f = sb.add_sym("Device", "C", cnt.next("C"), "10nF", node_x + 12.7, node_y + 12.7, fp=FP_C0603)
        sb.add_ortho(*c_f.pin("1"), node_x + 12.7, node_y)
        wire_pin_pwr(sb, c_f, "2", "GND", dy=2.54)

        cl = sb.add_sym("Diode", "BAV99", cnt.next("D"), "BAV99", node_x + 25.4, node_y + 12.7, rot=90, fp=FP_SOT23, mpn="BAV99,215")
        wire_pin_pwr(sb, cl, "2", "+3V3", dy=-2.54)
        wire_pin_pwr(sb, cl, "1", "GND", dy=2.54)
        sb.add_wire(*cl.pin("3"), cl.pin("3")[0], node_y)

    # Micropower Diode-OR GND-Switch Wakeup: 8x 1N4148WS (100V) -> 100k PU -> MCP6541T-I/OT (600nA)
    sb.add_text("DEEP-SLEEP GND-SWITCH WAKE (8x 1N4148WS 100V + MCP6541T 600nA @ 1.06V REF)", 25.4, 236.22, size=1.5)
    wake_bus_y = 266.7
    r_wpu = sb.add_sym("Device", "R", cnt.next("R"), "100k", 35.56, 254.0, fp=FP_R0603)
    wire_pin_pwr(sb, r_wpu, "1", "+3V3", dy=-2.54)
    sb.add_ortho(*r_wpu.pin("2"), 35.56, wake_bus_y)
    sb.add_wire(35.56, wake_bus_y, 236.22, wake_bus_y)
    sb.add_label("WAKE_DIODE_OR", 45.72, wake_bus_y)

    # 1N4148WS: pin 1=K (cathode to input terminal), pin 2=A (anode to WAKE_DIODE_OR); rot=270 -> pin 1 TOP, pin 2 BOTTOM
    for idx in range(8):
        dx = 60.96 + idx * 20.32
        dw = sb.add_sym("Diode", "1N4148WS", cnt.next("D"), "1N4148WS", dx, 256.54, rot=270, fp=FP_SOD323, mpn="1N4148WS")
        wire_pin_lbl(sb, dw, "1", f"IN_TERM_{idx + 1}", dx=0, dy=-5.08, rot=90)
        sb.add_ortho(*dw.pin("2"), dx, wake_bus_y)

    # Reference divider: 1M / 470k -> 3.3V * 470 / 1470 = 1.055V (2.2uA quiescent) + 10nF noise bypass
    r_ref1 = sb.add_sym("Device", "R", cnt.next("R"), "1M_1%", 210.82, 243.84, fp=FP_R0603)
    r_ref2 = sb.add_sym("Device", "R", cnt.next("R"), "470k_1%", 210.82, 256.54, fp=FP_R0603)
    wire_pin_pwr(sb, r_ref1, "1", "+3V3", dy=-2.54)
    sb.add_ortho(*r_ref1.pin("2"), *r_ref2.pin("1"))
    wire_pin_pwr(sb, r_ref2, "2", "GND", dy=2.54)
    rx, ry = r_ref1.pin("2")
    sb.add_label("WAKE_VREF", rx, ry)
    c_ref = sb.add_sym("Device", "C", cnt.next("C"), "10nF", 220.98, 256.54, fp=FP_C0603)
    sb.add_ortho(*c_ref.pin("1"), rx, ry)
    wire_pin_pwr(sb, c_ref, "2", "GND", dy=2.54)

    u25 = sb.add_sym("switchbot", "MCP6541T-I/OT", "U25", "MCP6541T-I/OT", 256.54, 259.08, mpn="MCP6541T-I/OT", lcsc="C80839")
    wire_pin_pwr(sb, u25, "5", "+3V3", dy=-2.54)
    wire_pin_pwr(sb, u25, "2", "GND", dy=2.54)
    c_u25 = sb.add_sym("Device", "C", cnt.next("C"), "100nF", 238.76, 246.38, fp=FP_C0603)
    wire_pin_pwr(sb, c_u25, "1", "+3V3", dy=-2.54)
    wire_pin_pwr(sb, c_u25, "2", "GND", dy=2.54)
    sb.add_ortho(*u25.pin("3"), 236.22, wake_bus_y)
    wire_pin_lbl(sb, u25, "4", "WAKE_VREF", dx=-5.08, justify="right")
    wire_pin_glbl(sb, u25, "1", "INPUT_WAKE_N", dx=10.16, shape="output")

    # Dedicated Ignition / ACC Wakeup (D11 SMAJ24CA -> 47k/15k + BAV99)
    sb.add_text("DEDICATED IGNITION / ACC WAKE (IGN_SENSE -> IO6)", 304.8, 236.22, size=1.5)
    d11 = sb.add_sym("Diode", "SMAJ24CA", "D11", "SMAJ24CA", 317.5, 261.62, rot=270, fp=FP_SMA, mpn="SMAJ24CA")
    wire_pin_lbl(sb, d11, "1", "IGN_TERM", dx=0, dy=-5.08, rot=90)
    wire_pin_pwr(sb, d11, "2", "GND", dy=2.54)

    r_ig1 = sb.add_sym("Device", "R", cnt.next("R"), "47k", 335.28, 248.92, rot=90, fp=FP_R0603)
    sb.add_ortho(*r_ig1.pin("1"), *d11.pin("1"))
    ig_x, ig_y = round(r_ig1.pin("2")[0] + 15.24, 2), round(r_ig1.pin("2")[1], 2)
    sb.add_wire(*r_ig1.pin("2"), ig_x + 35.56, ig_y)
    sb.add_global_label("IGN_SENSE", ig_x + 35.56, ig_y, shape="output")

    r_ig2 = sb.add_sym("Device", "R", cnt.next("R"), "15k", ig_x, ig_y + 12.7, fp=FP_R0603)
    sb.add_ortho(*r_ig2.pin("1"), ig_x, ig_y)
    wire_pin_pwr(sb, r_ig2, "2", "GND", dy=2.54)

    c_ig = sb.add_sym("Device", "C", cnt.next("C"), "100nF", ig_x + 12.7, ig_y + 12.7, fp=FP_C0603)
    sb.add_ortho(*c_ig.pin("1"), ig_x + 12.7, ig_y)
    wire_pin_pwr(sb, c_ig, "2", "GND", dy=2.54)

    cl_ig = sb.add_sym("Diode", "BAV99", cnt.next("D"), "BAV99", ig_x + 22.86, ig_y + 12.7, rot=90, fp=FP_SOT23, mpn="BAV99,215")
    wire_pin_pwr(sb, cl_ig, "2", "+3V3", dy=-2.54)
    wire_pin_pwr(sb, cl_ig, "1", "GND", dy=2.54)
    sb.add_wire(*cl_ig.pin("3"), cl_ig.pin("3")[0], ig_y)

    sb.write(HW_DIR / "inputs_universal.kicad_sch")


# ==============================================================================
# SHEET 6: JEEP JK CAN-IHS & RGB SHOWS (7th BTS7004 eFUSE + DIRECT 3.3V FETS)
# ==============================================================================
def build_can_rgb(cache: SymbolLibraryCache, cnt: GlobalCounter) -> None:
    sb = SheetBuilder(cache, cnt, "can_and_rgb.kicad_sch", SHEETS[4][2], "6", "Jeep JK CAN-IHS & RGB Lighting")

    # --- 1. Jeep JK CAN-IHS (125 kbps, U14 VCC = V_5V_SYS) ---
    sb.add_text("1. JEEP WRANGLER JK CAN-IHS (125 kbps, TCAN1044VDRQ1, SPLIT TERM OPEN BY DEFAULT)", 25.4, 20.32)
    u14 = sb.add_sym("switchbot", "TCAN1044VDRQ1", "U14", "TCAN1044VDRQ1", 66.04, 53.34, mpn="TCAN1044VDRQ1", lcsc="C1852061")
    wire_pin_glbl(sb, u14, "1", "CAN_TX", dx=-7.62, shape="input", justify="right")
    wire_pin_glbl(sb, u14, "4", "CAN_RX", dx=-7.62, shape="output", justify="right")
    wire_pin_pwr(sb, u14, "5", "+3V3", dx=-5.08, dy=0)
    wire_pin_glbl(sb, u14, "8", "CAN_STB", dx=-7.62, shape="input", justify="right")
    wire_pin_glbl(sb, u14, "3", "V_5V_SYS", dx=0, dy=-2.54, rot=90)
    wire_pin_pwr(sb, u14, "2", "GND", dy=2.54)

    c_can1 = sb.add_sym("Device", "C", cnt.next("C"), "100nF", 45.72, 38.1, fp=FP_C0603)
    wire_pin_glbl(sb, c_can1, "1", "V_5V_SYS", dx=0, dy=-2.54, rot=90)
    wire_pin_pwr(sb, c_can1, "2", "GND", dy=2.54)
    c_can2 = sb.add_sym("Device", "C", cnt.next("C"), "100nF", 35.56, 38.1, fp=FP_C0603)
    wire_pin_pwr(sb, c_can2, "1", "+3V3", dy=-2.54)
    wire_pin_pwr(sb, c_can2, "2", "GND", dy=2.54)

    l3 = sb.add_sym("Filter", "Choke_CommonMode_FerriteCore_1234", "L3", "ACT45B-510", 104.14, 53.34, fp=FP_L_CMC, mpn="ACT45B-510-2P-TL003")
    sb.add_ortho(*u14.pin("7"), *l3.pin("1"))
    u14_6x, u14_6y = u14.pin("6")
    l3_4x, l3_4y = l3.pin("4")
    sb.add_wire(u14_6x, u14_6y, u14_6x + 5.08, u14_6y)
    sb.add_wire(u14_6x + 5.08, u14_6y, u14_6x + 5.08, 60.96)
    sb.add_wire(u14_6x + 5.08, 60.96, l3_4x, 60.96)
    sb.add_wire(l3_4x, 60.96, l3_4x, l3_4y)

    d15 = sb.add_sym("Power_Protection", "NUP2105L", "D15", "PESD2CAN", 132.08, 66.04, fp=FP_SOT23, mpn="PESD2CAN")
    wire_pin_pwr(sb, d15, "3", "GND", dy=2.54)

    j12 = sb.add_sym("Connector", "Screw_Terminal_01x03", "J12", "CAN_IHS_BUS", 162.56, 55.88, fp=FP_TB_3P, mpn="MKDS-1-3-3.81")
    wire_pin_pwr(sb, j12, "3", "GND", dx=-5.08, dy=0)

    canh_y = l3.pin("2")[1]
    canl_y = j12.pin("2")[1]
    sb.add_wire(*l3.pin("2"), 154.94, canh_y)
    sb.add_ortho(154.94, canh_y, *j12.pin("1"), h_first=False)
    sb.add_label("CAN_BUS_H", 121.92, canh_y)

    l3_3x, l3_3y = l3.pin("3")
    sb.add_wire(l3_3x, l3_3y, l3_3x - 2.54, l3_3y)
    sb.add_wire(l3_3x - 2.54, l3_3y, l3_3x - 2.54, 63.5)
    sb.add_wire(l3_3x - 2.54, 63.5, 114.3, 63.5)
    sb.add_ortho(114.3, 63.5, *j12.pin("2"), h_first=False)
    sb.add_label("CAN_BUS_L", 121.92, canl_y)
    sb.add_ortho(*d15.pin("1"), d15.pin("1")[0], canh_y)
    sb.add_ortho(*d15.pin("2"), d15.pin("2")[0], canl_y)

    r_t1 = sb.add_sym("Device", "R", cnt.next("R"), "62_1%", 149.86, 68.58, fp=FP_R0603)
    r_t2 = sb.add_sym("Device", "R", cnt.next("R"), "62_1%", 142.24, 68.58, fp=FP_R0603)
    jp1 = sb.add_sym("Connector_Generic", "Conn_01x02", "JP1", "CAN_TERM", 121.92, 81.28, fp=FP_HDR_1X2, mpn="HDR-2.54-1x2")
    sb.add_ortho(*r_t1.pin("1"), 149.86, canh_y)
    sb.add_ortho(*r_t2.pin("1"), 142.24, canl_y)
    sb.add_ortho(*r_t1.pin("2"), *jp1.pin("1"), h_first=False)
    sb.add_ortho(*r_t2.pin("2"), *jp1.pin("2"), h_first=False)

    # --- 2. 2x Addressable Digital RGB Channels -> Consolidated 6-pos J13 + Shared D12 USBLC6 ---
    sb.add_text("2. DUAL 5V ADDRESSABLE RGB (2x SN74AHCT1G125 + 1.1A PTC + USBLC6 ESD -> J13 6-POS)", 200.66, 20.32)
    f2 = sb.add_sym("Device", "Polyfuse", "F2", "1.1A_PTC", 215.9, 35.56, rot=90, fp=FP_FUSE1812, mpn="1812L110/33MR")
    wire_pin_glbl(sb, f2, "1", "V_5V_AUX", dx=-5.08, shape="input", justify="right")
    f2_2x, f2_2y = f2.pin("2")
    sb.add_wire(f2_2x, f2_2y, f2_2x + 10.16, f2_2y)
    sb.add_label("V_5V_LED", f2_2x + 10.16, f2_2y)

    q5 = sb.add_sym("Transistor_FET", "AO3400A", "Q5", "AO3400A", 218.44, 60.96, fp=FP_SOT23, mpn="AO3400A")
    wire_pin_glbl(sb, q5, "1", "LED_5V_EN", dx=-5.08, shape="input", justify="right")
    wire_pin_pwr(sb, q5, "2", "GND", dy=2.54)
    r_oe = sb.add_sym("Device", "R", cnt.next("R"), "10k", 220.98, 48.26, fp=FP_R0603)
    wire_pin_glbl(sb, r_oe, "1", "V_5V_AUX", dx=0, dy=-2.54, rot=90)
    sb.add_ortho(*r_oe.pin("2"), *q5.pin("3"))
    wire_pin_lbl(sb, q5, "3", "LED_OE_N", dx=7.62)

    j13 = sb.add_sym("Connector", "Screw_Terminal_01x06", "J13", "ADDR_RGB_DUAL", 355.6, 76.2, fp=FP_TB_6P_381, mpn="MKDS-1-6-3.81")
    wire_pin_lbl(sb, j13, "1", "V_5V_LED", dx=-5.08, justify="right")
    wire_pin_lbl(sb, j13, "2", "RGB_D1_OUT", dx=-5.08, justify="right")
    wire_pin_pwr(sb, j13, "3", "GND", dx=-5.08, dy=0)
    wire_pin_lbl(sb, j13, "4", "V_5V_LED", dx=-5.08, justify="right")
    wire_pin_lbl(sb, j13, "5", "RGB_D2_OUT", dx=-5.08, justify="right")
    wire_pin_pwr(sb, j13, "6", "GND", dx=-5.08, dy=0)

    # Shared USBLC6 ESD array protecting both RGB_D1_OUT and RGB_D2_OUT
    d12 = sb.add_sym("Power_Protection", "USBLC6-2SC6", "D12", "USBLC6-2SC6", 317.5, 76.2, fp=FP_SOT23_6, mpn="USBLC6-2SC6")
    wire_pin_pwr(sb, d12, "2", "GND", dy=5.08)
    wire_pin_glbl(sb, d12, "5", "V_5V_AUX", dx=0, dy=-5.08, rot=90)
    wire_pin_lbl(sb, d12, "1", "RGB_D1_OUT", dx=-5.08, justify="right")
    wire_pin_nc(sb, d12, "6")
    wire_pin_lbl(sb, d12, "3", "RGB_D2_OUT", dx=-5.08, justify="right")
    wire_pin_nc(sb, d12, "4")

    for idx, (uref, sig_in, sig_out) in enumerate([
        ("U19", "ADDR_LED1_DATA", "RGB_D1_OUT"),
        ("U20", "ADDR_LED2_DATA", "RGB_D2_OUT"),
    ]):
        by = 53.34 + idx * 45.72
        buf = sb.add_sym("74xGxx", "74AHCT1G125", uref, "SN74AHCT1G125DBVR", 269.24, by, fp=FP_SOT23_5, mpn="SN74AHCT1G125DBVR", lcsc="C7484")
        wire_pin_glbl(sb, buf, "5", "V_5V_AUX", dx=0, dy=-2.54, rot=90)
        wire_pin_pwr(sb, buf, "3", "GND", dy=2.54)
        wire_pin_lbl(sb, buf, "1", "LED_OE_N", dx=0, dy=-5.08, rot=90)
        wire_pin_glbl(sb, buf, "2", sig_in, dx=-7.62, shape="input", justify="right")

        c_b = sb.add_sym("Device", "C", cnt.next("C"), "100nF", 248.92, by + 12.7, fp=FP_C0603)
        wire_pin_glbl(sb, c_b, "1", "V_5V_AUX", dx=0, dy=-2.54, rot=90)
        wire_pin_pwr(sb, c_b, "2", "GND", dy=2.54)

        r_damp = sb.add_sym("Device", "R", cnt.next("R"), "330", 294.64, by, rot=90, fp=FP_R0603)
        sb.add_ortho(*buf.pin("4"), *r_damp.pin("1"))
        wire_pin_lbl(sb, r_damp, "2", sig_out, dx=5.08)

    # --- 3. Analog 12V RGBW Zone (U21 7th BTS7004 eFuse + 4x AO3400A Direct 3.3V PWM -> J15) ---
    sb.add_text("3. ANALOG 12V RGBW ZONE (U21 BTS7004 RESETTABLE EFUSE + 4x AO3400A DIRECT 3.3V PWM)", 25.4, 134.62)
    u21 = sb.add_sym("Power_Management", "BTS7004-1EPP", "U21", "BTS7004-1EPP", 66.04, 165.1, fp="Package_SO:Infineon_PG-TSDSO-14-22", mpn="BTS7004-1EPP")
    wire_pin_pwr(sb, u21, "15", "+12V", dy=-2.54)
    wire_pin_glbl(sb, u21, "1", "PROFET_GND", dx=0, dy=2.54, rot=90)
    wire_pin_glbl(sb, u21, "3", "PROFET_DEN", dx=-7.62, shape="input", justify="right")

    r_rgbw_in = sb.add_sym("Device", "R", cnt.next("R"), "1k", 45.72, 162.56, rot=90, fp=FP_R0603)
    sb.add_ortho(*r_rgbw_in.pin("2"), *u21.pin("2"))
    wire_pin_glbl(sb, r_rgbw_in, "1", "RGBW_EN", dx=-5.08, shape="input", justify="right")

    # IS telemetry -> IO3 (RGBW_IS)
    u21_isx, u21_isy = u21.pin("4")
    sb.add_wire(u21_isx, u21_isy, u21_isx - 10.16, u21_isy)
    r_rgbw_sense = sb.add_sym("Device", "R", cnt.next("R"), "1.2k_1%", u21_isx - 10.16, u21_isy + 10.16, fp=FP_R0603)
    sb.add_ortho(u21_isx - 10.16, u21_isy, *r_rgbw_sense.pin("1"))
    wire_pin_pwr(sb, r_rgbw_sense, "2", "GND", dy=2.54)
    r_rgbw_rc = sb.add_sym("Device", "R", cnt.next("R"), "1k", u21_isx - 20.32, u21_isy + 5.08, rot=90, fp=FP_R0603)
    sb.add_ortho(u21_isx - 10.16, u21_isy, *r_rgbw_rc.pin("2"))
    r1x, r1y = r_rgbw_rc.pin("1")
    sb.add_wire(r1x, r1y, r1x - 17.78, r1y)
    sb.add_global_label("RGBW_IS", r1x - 17.78, r1y, shape="output", justify="right")
    c_ris = sb.add_sym("Device", "C", cnt.next("C"), "10nF", r1x - 5.08, r1y + 10.16, fp=FP_C0603)
    sb.add_ortho(*c_ris.pin("1"), r1x - 5.08, r1y)
    wire_pin_pwr(sb, c_ris, "2", "GND", dy=2.54)
    cl_ris = sb.add_sym("Diode", "BAV99", cnt.next("D"), "BAV99", r1x - 12.7, r1y + 12.7, rot=90, fp=FP_SOT23, mpn="BAV99,215")
    wire_pin_pwr(sb, cl_ris, "2", "+3V3", dy=-2.54)
    wire_pin_pwr(sb, cl_ris, "1", "GND", dy=2.54)
    sb.add_wire(*cl_ris.pin("3"), cl_ris.pin("3")[0], r1y)

    rgbw_out_pins = ["8", "9", "10", "12", "13", "14"]
    ox, oy = u21.pin(rgbw_out_pins[0])
    for op in rgbw_out_pins[1:]:
        sb.add_ortho(ox, oy, *u21.pin(op))
    sb.add_wire(ox, oy, ox + 10.16, oy)
    sb.add_label("V_12V_RGBW", ox + 10.16, oy)

    j15 = sb.add_sym("Connector", "Screw_Terminal_01x05", "J15", "RGBW_12V_ZONE", 355.6, 177.8, fp=FP_TB_5P, mpn="MKDS-1,5-5-5.08")
    wire_pin_lbl(sb, j15, "1", "V_12V_RGBW", dx=-7.62, justify="right")

    colors = [("R", "Q1"), ("G", "Q2"), ("B", "Q3"), ("W", "Q4")]
    for idx, (cname, qref) in enumerate(colors):
        cx = 127.0 + idx * 50.8
        cy = 187.96
        q = sb.add_sym("Transistor_FET", "AO3400A", qref, "AO3400A", cx, cy, fp=FP_SOT23, mpn="AO3400A")
        wire_pin_pwr(sb, q, "2", "GND", dy=2.54)
        r_g = sb.add_sym("Device", "R", cnt.next("R"), "100", cx - 15.24, cy + 2.54, rot=90, fp=FP_R0603)
        sb.add_ortho(*r_g.pin("2"), *q.pin("1"))
        sb.add_wire(*r_g.pin("1"), r_g.pin("1")[0] - 10.16, r_g.pin("1")[1])
        sb.add_global_label(f"RGBW_{cname}_PWM", r_g.pin("1")[0] - 10.16, r_g.pin("1")[1], shape="input", justify="right")

        r_pd = sb.add_sym("Device", "R", cnt.next("R"), "10k", r_g.pin("1")[0] - 5.08, cy + 12.7, fp=FP_R0603)
        sb.add_ortho(*r_pd.pin("1"), r_g.pin("1")[0] - 5.08, r_g.pin("1")[1])
        wire_pin_pwr(sb, r_pd, "2", "GND", dy=2.54)

        dx, dy = q.pin("3")
        sb.add_wire(dx, dy, dx, dy - 10.16)
        sb.add_label(f"RGBW_{cname}_N", dx, dy - 10.16)
        wire_pin_lbl(sb, j15, str(2 + idx), f"RGBW_{cname}_N", dx=-7.62, justify="right")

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
    print("Successfully generated all 6 KiCad 9 Rev B schematic sheets!")


if __name__ == "__main__":
    main()
