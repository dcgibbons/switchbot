#!/usr/bin/env python3
"""Generate hardware/lib/switchbot.kicad_sym with cloned and custom Rev A symbols."""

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
):
    sym = cache.get_flattened_symbol(src_lib, src_name, full_id=new_name)
    # Rename unit sub-symbols from src_name_* -> new_name_*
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


def make_tps7b8150():
    """TI TPS7B8150QDRVRQ1 WSON-6-1EP 5V Automotive Ultra-Low-Iq LDO."""
    return [
        "symbol",
        quote("TPS7B8150QDRVRQ1"),
        ["pin_names", ["offset", "1.016"]],
        ["exclude_from_sim", "no"],
        ["in_bom", "yes"],
        ["on_board", "yes"],
        ["property", quote("Reference"), quote("U"), ["at", "-7.62", "8.89", "0"], ["effects", ["font", ["size", "1.27", "1.27"]]]],
        ["property", quote("Value"), quote("TPS7B8150QDRVRQ1"), ["at", "0", "8.89", "0"], ["effects", ["font", ["size", "1.27", "1.27"]]]],
        ["property", quote("Footprint"), quote("Package_SON:WSON-6-1EP_2x2mm_P0.65mm_EP1x1.6mm_ThermalVias"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        ["property", quote("Datasheet"), quote("https://www.ti.com/lit/ds/symlink/tps7b81-q1.pdf"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        ["property", quote("MPN"), quote("TPS7B8150QDRVRQ1"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        ["property", quote("LCSC"), quote("TBD_VERIFY"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        [
            "symbol",
            quote("TPS7B8150QDRVRQ1_0_1"),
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
            quote("TPS7B8150QDRVRQ1_1_1"),
            make_pin("power_in", -10.16, 5.08, 0, 2.54, "IN", "1"),
            make_pin("input", -10.16, 0.0, 0, 2.54, "EN", "2"),
            make_pin("no_connect", -10.16, -5.08, 0, 2.54, "DNC", "5"),
            make_pin("power_out", 10.16, 5.08, 180, 2.54, "OUT", "6"),
            make_pin("power_in", -2.54, -10.16, 90, 2.54, "GND", "3"),
            make_pin("power_in", 0.0, -10.16, 90, 2.54, "GND", "4"),
            make_pin("power_in", 2.54, -10.16, 90, 2.54, "EP", "7"),
        ],
    ]


def make_ao4406a():
    """Alpha & Omega AO4406A 30V 13A N-Channel Logic-Level MOSFET in SOIC-8."""
    return [
        "symbol",
        quote("AO4406A"),
        ["pin_names", ["offset", "1.016"]],
        ["exclude_from_sim", "no"],
        ["in_bom", "yes"],
        ["on_board", "yes"],
        ["property", quote("Reference"), quote("Q"), ["at", "-7.62", "8.89", "0"], ["effects", ["font", ["size", "1.27", "1.27"]]]],
        ["property", quote("Value"), quote("AO4406A"), ["at", "2.54", "8.89", "0"], ["effects", ["font", ["size", "1.27", "1.27"]]]],
        ["property", quote("Footprint"), quote("Package_SO:SOIC-8_3.9x4.9mm_P1.27mm"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        ["property", quote("Datasheet"), quote("https://aosmd.com/res/datasheets/AO4406A.pdf"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        ["property", quote("MPN"), quote("AO4406A"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        ["property", quote("LCSC"), quote("TBD_VERIFY"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        [
            "symbol",
            quote("AO4406A_0_1"),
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
            quote("AO4406A_1_1"),
            make_pin("passive", -10.16, -2.54, 0, 2.54, "G", "4"),
            make_pin("passive", -2.54, -10.16, 90, 2.54, "S1", "1"),
            make_pin("passive", 0.0, -10.16, 90, 2.54, "S2", "2"),
            make_pin("passive", 2.54, -10.16, 90, 2.54, "S3", "3"),
            make_pin("passive", -2.54, 10.16, 270, 2.54, "D5", "5"),
            make_pin("passive", 0.0, 10.16, 270, 2.54, "D6", "6"),
            make_pin("passive", 2.54, 10.16, 270, 2.54, "D7", "7"),
            make_pin("passive", 5.08, 10.16, 270, 2.54, "D8", "8"),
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


def make_lm66200():
    """TI LM66200DRLR 5.5V 2.5A Dual Ideal Diode Power Mux in 8-pin SOT-583 (DRL)."""
    return [
        "symbol",
        quote("LM66200DRLR"),
        ["pin_names", ["offset", "1.016"]],
        ["exclude_from_sim", "no"],
        ["in_bom", "yes"],
        ["on_board", "yes"],
        ["property", quote("Reference"), quote("U"), ["at", "-7.62", "8.89", "0"], ["effects", ["font", ["size", "1.27", "1.27"]]]],
        ["property", quote("Value"), quote("LM66200DRLR"), ["at", "2.54", "8.89", "0"], ["effects", ["font", ["size", "1.27", "1.27"]]]],
        ["property", quote("Footprint"), quote("Package_TO_SOT_SMD:SOT-583-8"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        ["property", quote("Datasheet"), quote("https://www.ti.com/lit/ds/symlink/lm66200.pdf"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        ["property", quote("MPN"), quote("LM66200DRLR"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        ["property", quote("LCSC"), quote("C3235556"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        [
            "symbol",
            quote("LM66200DRLR_0_1"),
            [
                "rectangle",
                ["start", "-10.16", "7.62"],
                ["end", "10.16", "-7.62"],
                ["stroke", ["width", "0.254"], ["type", "default"]],
                ["fill", ["type", "background"]],
            ],
        ],
        [
            "symbol",
            quote("LM66200DRLR_1_1"),
            make_pin("power_in", -12.7, 5.08, 0, 2.54, "VIN1", "3"),
            make_pin("power_in", -12.7, 0.0, 0, 2.54, "VIN2", "6"),
            make_pin("input", -12.7, -5.08, 0, 2.54, "ON", "4"),
            make_pin("power_out", 12.7, 5.08, 180, 2.54, "VOUT", "2"),
            make_pin("passive", 12.7, 2.54, 180, 2.54, "VOUT", "7"),
            make_pin("open_collector", 12.7, -2.54, 180, 2.54, "ST", "8"),
            make_pin("power_in", -2.54, -10.16, 90, 2.54, "GND", "1"),
            make_pin("power_in", 2.54, -10.16, 90, 2.54, "GND", "5"),
        ],
    ]


def make_lm393():
    """Single-unit LM393 Dual Open-Collector Comparator in SOIC-8 (both channels explicit)."""
    return [
        "symbol",
        quote("LM393"),
        ["pin_names", ["offset", "1.016"]],
        ["exclude_from_sim", "no"],
        ["in_bom", "yes"],
        ["on_board", "yes"],
        ["property", quote("Reference"), quote("U"), ["at", "-7.62", "11.43", "0"], ["effects", ["font", ["size", "1.27", "1.27"]]]],
        ["property", quote("Value"), quote("LM393"), ["at", "2.54", "11.43", "0"], ["effects", ["font", ["size", "1.27", "1.27"]]]],
        ["property", quote("Footprint"), quote("Package_SO:SOIC-8_3.9x4.9mm_P1.27mm"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        ["property", quote("Datasheet"), quote("https://www.ti.com/lit/ds/symlink/lm393-n.pdf"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        ["property", quote("MPN"), quote("LM393"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        ["property", quote("LCSC"), quote("C2829427"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        [
            "symbol",
            quote("LM393_0_1"),
            [
                "rectangle",
                ["start", "-10.16", "10.16"],
                ["end", "10.16", "-10.16"],
                ["stroke", ["width", "0.254"], ["type", "default"]],
                ["fill", ["type", "background"]],
            ],
        ],
        [
            "symbol",
            quote("LM393_1_1"),
            make_pin("power_in", 0.0, 12.7, 270, 2.54, "VCC", "8"),
            make_pin("power_in", 0.0, -12.7, 90, 2.54, "GND", "4"),
            make_pin("input", -12.7, 5.08, 0, 2.54, "INA+", "3"),
            make_pin("input", -12.7, 2.54, 0, 2.54, "INA-", "2"),
            make_pin("open_collector", 12.7, 5.08, 180, 2.54, "OUTA", "1"),
            make_pin("input", -12.7, -2.54, 0, 2.54, "INB+", "5"),
            make_pin("input", -12.7, -5.08, 0, 2.54, "INB-", "6"),
            make_pin("open_collector", 12.7, -2.54, 180, 2.54, "OUTB", "7"),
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
            "TBD_VERIFY",
            "https://www.ti.com/lit/ds/symlink/lmr36520.pdf",
        ),
        make_tps7b8150(),
        clone_symbol(
            cache,
            "Power_Management",
            "BTS50010-1TAD",
            "BTS50015-1TAD",
            "Package_TO_SOT_SMD:TO-263-7_TabPin4",
            "BTS500151TADATMA2",
            "TBD_VERIFY",
            "https://www.infineon.com/dgdl/Infineon-BTS50015-1TAD-DataSheet-v01_00-EN.pdf",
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
        make_ao4406a(),
        clone_symbol(
            cache,
            "Diode",
            "SMAJ24CA",
            "SMDJ24CA",
            "Diode_SMD:D_SMC",
            "SMDJ24CA",
            "TBD_VERIFY",
            "https://www.littelfuse.com/media?resourcetype=datasheets&itemid=d9a224ea-1f8e-4821-8f2f-946458732a4f",
        ),
        clone_symbol(
            cache,
            "Diode",
            "SMAJ24CA",
            "SMBJ24CA",
            "Diode_SMD:D_SMB",
            "SMBJ24CA",
            "TBD_VERIFY",
            "https://www.littelfuse.com/media?resourcetype=datasheets&itemid=4f2e1745-8c04-4d38-b4c4-7152e27d293f",
        ),
        make_m6_stud(),
        make_lm66200(),
        make_lm393(),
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
