#!/usr/bin/env python3
"""Generate hardware/lib/switchbot.kicad_sym with cloned and custom Rev C symbols."""

from pathlib import Path
from kicad_utils import (
    SymbolLibraryCache,
    format_sexpr,
    quote,
    set_sym_property,
    unquote,
)

ROOT = Path(__file__).resolve().parent.parent
OUT_LIB = ROOT / "lib" / "switchbot.kicad_sym"


def clone_symbol(
    cache: SymbolLibraryCache,
    src_lib: str,
    src_name: str,
    new_name: str,
    footprint: str,
    mpn: str,
    lcsc: str = "",
    datasheet: str = "",
    ref_prefix: str = "",
    desc: str = "",
):
    sym = cache.get_flattened_symbol(src_lib, src_name, full_id=new_name)
    for item in sym[2:]:
        if isinstance(item, list) and item and item[0] == "symbol":
            sub_name = unquote(item[1])
            if sub_name.startswith(src_name + "_"):
                item[1] = quote(new_name + sub_name[len(src_name):])

    set_sym_property(sym, "Value", new_name)
    set_sym_property(sym, "Footprint", footprint, hide=True)
    if ref_prefix:
        set_sym_property(sym, "Reference", ref_prefix)
    if datasheet:
        set_sym_property(sym, "Datasheet", datasheet, hide=True)
    if desc:
        set_sym_property(sym, "Description", desc, hide=True)
    set_sym_property(sym, "MPN", mpn, hide=True)
    if lcsc:
        set_sym_property(sym, "LCSC", lcsc, hide=True)
    return sym


def make_pin(etype: str, x: float, y: float, rot: int, length: float, name: str, num: str):
    return [
        "pin",
        etype,
        "line",
        ["at", str(x), str(y), str(rot)],
        ["length", str(length)],
        ["name", quote(name), ["effects", ["font", ["size", "1.27", "1.27"]]]],
        ["number", quote(num), ["effects", ["font", ["size", "1.27", "1.27"]]]],
    ]


def make_tlv62569():
    """TI TLV62569DBVR 2.7-5.5V 2A Synchronous Buck Regulator (SOT-23-5, 0.6V ref)."""
    return [
        "symbol",
        quote("TLV62569DBVR"),
        ["pin_names", ["offset", "1.016"]],
        ["exclude_from_sim", "no"],
        ["in_bom", "yes"],
        ["on_board", "yes"],
        ["property", quote("Reference"), quote("U"), ["at", "-7.62", "8.89", "0"], ["effects", ["font", ["size", "1.27", "1.27"]]]],
        ["property", quote("Value"), quote("TLV62569DBVR"), ["at", "2.54", "8.89", "0"], ["effects", ["font", ["size", "1.27", "1.27"]]]],
        ["property", quote("Footprint"), quote("Package_TO_SOT_SMD:SOT-23-5"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        ["property", quote("Datasheet"), quote("https://www.ti.com/lit/ds/symlink/tlv62569.pdf"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        ["property", quote("MPN"), quote("TLV62569DBVR"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        ["property", quote("LCSC"), quote("C141836"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        [
            "symbol",
            quote("TLV62569DBVR_0_1"),
            [
                "rectangle",
                ["start", "-7.62", "7.62"],
                ["end", "7.62", "-7.62"],
                ["stroke", ["width", "0.254"], ["type", "default"]],
                ["fill", ["type", "background"]],
            ],
        ],
        [
            "symbol",
            quote("TLV62569DBVR_1_1"),
            make_pin("power_in", -10.16, 5.08, 0, 2.54, "VIN", "4"),
            make_pin("input", -10.16, -2.54, 0, 2.54, "EN", "1"),
            make_pin("power_out", 10.16, 5.08, 180, 2.54, "SW", "3"),
            make_pin("input", 10.16, -2.54, 180, 2.54, "FB", "5"),
            make_pin("power_in", 0.0, -10.16, 90, 2.54, "GND", "2"),
        ],
    ]


def make_mcp6541():
    """Microchip MCP6541T-I/OT 600nA Rail-to-Rail Push-Pull Comparator (SOT-23-5)."""
    return [
        "symbol",
        quote("MCP6541T-I/OT"),
        ["pin_names", ["offset", "1.016"]],
        ["exclude_from_sim", "no"],
        ["in_bom", "yes"],
        ["on_board", "yes"],
        ["property", quote("Reference"), quote("U"), ["at", "-7.62", "8.89", "0"], ["effects", ["font", ["size", "1.27", "1.27"]]]],
        ["property", quote("Value"), quote("MCP6541T-I/OT"), ["at", "2.54", "8.89", "0"], ["effects", ["font", ["size", "1.27", "1.27"]]]],
        ["property", quote("Footprint"), quote("Package_TO_SOT_SMD:SOT-23-5"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        ["property", quote("Datasheet"), quote("https://ww1.microchip.com/downloads/en/DeviceDoc/21696H.pdf"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        ["property", quote("MPN"), quote("MCP6541T-I/OT"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        ["property", quote("LCSC"), quote("C80839"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        [
            "symbol",
            quote("MCP6541T-I/OT_0_1"),
            [
                "rectangle",
                ["start", "-7.62", "7.62"],
                ["end", "7.62", "-7.62"],
                ["stroke", ["width", "0.254"], ["type", "default"]],
                ["fill", ["type", "background"]],
            ],
        ],
        [
            "symbol",
            quote("MCP6541T-I/OT_1_1"),
            make_pin("power_in", 0.0, 10.16, 270, 2.54, "VDD", "5"),
            make_pin("power_in", 0.0, -10.16, 90, 2.54, "VSS", "2"),
            make_pin("input", -10.16, 2.54, 0, 2.54, "IN+", "3"),
            make_pin("input", -10.16, -2.54, 0, 2.54, "IN-", "4"),
            make_pin("output", 10.16, 0.0, 180, 2.54, "OUT", "1"),
        ],
    ]


def make_m6_stud():
    """M6 PCB High-Current Power Stud Terminal (Keystone 7792)."""
    return [
        "symbol",
        quote("M6_Power_Stud"),
        ["pin_names", ["offset", "1.016"]],
        ["exclude_from_sim", "no"],
        ["in_bom", "yes"],
        ["on_board", "yes"],
        ["property", quote("Reference"), quote("J"), ["at", "0", "5.08", "0"], ["effects", ["font", ["size", "1.27", "1.27"]]]],
        ["property", quote("Value"), quote("M6_Power_Stud"), ["at", "0", "-5.08", "0"], ["effects", ["font", ["size", "1.27", "1.27"]]]],
        ["property", quote("Footprint"), quote("MountingHole:MountingHole_6.4mm_M6_Pad_Via"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        ["property", quote("Datasheet"), quote("https://www.keyelco.com/product.cfm/product_id/1039"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        ["property", quote("MPN"), quote("7792"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        ["property", quote("LCSC"), quote("TBD_VERIFY"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        [
            "symbol",
            quote("M6_Power_Stud_0_1"),
            [
                "circle",
                ["center", "0", "0"],
                ["radius", "2.54"],
                ["stroke", ["width", "0.254"], ["type", "default"]],
                ["fill", ["type", "background"]],
            ],
        ],
        [
            "symbol",
            quote("M6_Power_Stud_1_1"),
            make_pin("passive", 5.08, 0.0, 180, 2.54, "STUD", "1"),
        ],
    ]


def main():
    cache = SymbolLibraryCache()
    symbols = [
        clone_symbol(
            cache,
            "Regulator_Switching",
            "LMR36510ADDA",
            "LMR36520ADDAR",
            "Package_SO:Texas_HTSOP-8-1EP_3.9x4.9mm_P1.27mm_EP2.95x4.9mm_Mask2.4x3.1mm_ThermalVias",
            "LMR36520ADDAR",
            "C2879422",
            "https://www.ti.com/lit/ds/symlink/lmr36520.pdf",
        ),
        make_tlv62569(),
        make_mcp6541(),
        clone_symbol(
            cache,
            "Transistor_FET",
            "AO3400A",
            "CJ2310",
            "Package_TO_SOT_SMD:SOT-23",
            "CJ2310",
            "C75882",
            "https://www.lcsc.com/datasheet/lcsc_datasheet_1810171817_Jiangsu-Changjing-Electronics-Technology-Co--Ltd--CJ2310_C75882.pdf",
            desc="60V Vds, 3A Id, N-Channel MOSFET, SOT-23",
        ),
        clone_symbol(
            cache,
            "Device",
            "D_Zener",
            "SMAJ33A",
            "Diode_SMD:D_SMA",
            "SMAJ33A",
            "C223988",
            "https://www.littelfuse.com/media?resourcetype=datasheets&itemid=c7a26a0a-0835-4435-94cf-0c1c3e2e1d2f",
            ref_prefix="D",
        ),
        clone_symbol(
            cache,
            "Interface_CAN_LIN",
            "TJA1049T-3",
            "TCAN1044VDRQ1",
            "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
            "TCAN1044VDRQ1",
            "C1852061",
            "https://www.ti.com/lit/ds/symlink/tcan1044-q1.pdf",
        ),
        clone_symbol(
            cache,
            "Analog_Switch",
            "CD4051B",
            "CD74HC4051M96",
            "Package_SO:SOIC-16_3.9x9.9mm_P1.27mm",
            "CD74HC4051M96",
            "C132065",
            "https://www.ti.com/lit/ds/symlink/cd74hc4051.pdf",
        ),
        clone_symbol(
            cache,
            "Diode",
            "SMAJ24CA",
            "SMDJ24CA",
            "Diode_SMD:D_SMC",
            "SMDJ24CA",
            "C284061",
            "https://www.littelfuse.com/media?resourcetype=datasheets&itemid=d9a224ea-1f8e-4821-8f2f-946458732a4f",
        ),
    ]

    lib = [
        "kicad_symbol_lib",
        ["version", "20241209"],
        ["generator", quote("switchbot_build_symbol_lib")],
        ["generator_version", quote("9.0")],
        *symbols,
    ]

    OUT_LIB.parent.mkdir(parents=True, exist_ok=True)
    OUT_LIB.write_text(format_sexpr(lib) + "\n", encoding="utf-8")
    print(f"Wrote {OUT_LIB} with {len(symbols)} symbols")


if __name__ == "__main__":
    main()
