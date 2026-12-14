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


def make_tlv7011():
    """TI TLV7011DCKR -40..+125C 5uA Push-Pull Comparator (SC-70-5)."""
    return [
        "symbol",
        quote("TLV7011DCKR"),
        ["pin_names", ["offset", "1.016"]],
        ["exclude_from_sim", "no"],
        ["in_bom", "yes"],
        ["on_board", "yes"],
        ["property", quote("Reference"), quote("U"), ["at", "-7.62", "8.89", "0"], ["effects", ["font", ["size", "1.27", "1.27"]]]],
        ["property", quote("Value"), quote("TLV7011DCKR"), ["at", "2.54", "8.89", "0"], ["effects", ["font", ["size", "1.27", "1.27"]]]],
        ["property", quote("Footprint"), quote("Package_TO_SOT_SMD:SOT-353_SC-70-5"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        ["property", quote("Datasheet"), quote("https://www.ti.com/lit/ds/symlink/tlv7011.pdf"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        ["property", quote("MPN"), quote("TLV7011DCKR"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        ["property", quote("LCSC"), quote("C193688"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        [
            "symbol",
            quote("TLV7011DCKR_0_1"),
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
            quote("TLV7011DCKR_1_1"),
            make_pin("power_in", 0.0, 10.16, 270, 2.54, "V+", "5"),
            make_pin("power_in", 0.0, -10.16, 90, 2.54, "V-", "2"),
            make_pin("input", -10.16, 2.54, 0, 2.54, "IN+", "3"),
            make_pin("input", -10.16, -2.54, 0, 2.54, "IN-", "4"),
            make_pin("output", 10.16, 0.0, 180, 2.54, "OUT", "1"),
        ],
    ]


def make_sn74ahct125():
    """TI SN74AHCT125DR Quad 5V TTL-to-CMOS Buffer w/ OE_N (SOIC-14)."""
    return [
        "symbol",
        quote("SN74AHCT125DR"),
        ["pin_names", ["offset", "1.016"]],
        ["exclude_from_sim", "no"],
        ["in_bom", "yes"],
        ["on_board", "yes"],
        ["property", quote("Reference"), quote("U"), ["at", "-7.62", "15.24", "0"], ["effects", ["font", ["size", "1.27", "1.27"]]]],
        ["property", quote("Value"), quote("SN74AHCT125DR"), ["at", "2.54", "15.24", "0"], ["effects", ["font", ["size", "1.27", "1.27"]]]],
        ["property", quote("Footprint"), quote("Package_SO:SOIC-14_3.9x8.7mm_P1.27mm"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        ["property", quote("Datasheet"), quote("https://www.ti.com/lit/ds/symlink/sn74ahct125.pdf"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        ["property", quote("MPN"), quote("SN74AHCT125DR"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        ["property", quote("LCSC"), quote("C155176"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        [
            "symbol",
            quote("SN74AHCT125DR_0_1"),
            [
                "rectangle",
                ["start", "-7.62", "12.7"],
                ["end", "7.62", "-12.7"],
                ["stroke", ["width", "0.254"], ["type", "default"]],
                ["fill", ["type", "background"]],
            ],
        ],
        [
            "symbol",
            quote("SN74AHCT125DR_1_1"),
            make_pin("power_in", 0.0, 15.24, 270, 2.54, "VCC", "14"),
            make_pin("power_in", 0.0, -15.24, 90, 2.54, "GND", "7"),
            make_pin("input", -10.16, 10.16, 0, 2.54, "1~{OE}", "1"),
            make_pin("input", -10.16, 7.62, 0, 2.54, "1A", "2"),
            make_pin("tri_state", 10.16, 7.62, 180, 2.54, "1Y", "3"),
            make_pin("input", -10.16, 2.54, 0, 2.54, "2~{OE}", "4"),
            make_pin("input", -10.16, 0.0, 0, 2.54, "2A", "5"),
            make_pin("tri_state", 10.16, 0.0, 180, 2.54, "2Y", "6"),
            make_pin("input", -10.16, -2.54, 0, 2.54, "3~{OE}", "10"),
            make_pin("input", -10.16, -5.08, 0, 2.54, "3A", "9"),
            make_pin("tri_state", 10.16, -5.08, 180, 2.54, "3Y", "8"),
            make_pin("input", -10.16, -7.62, 0, 2.54, "4~{OE}", "13"),
            make_pin("input", -10.16, -10.16, 0, 2.54, "4A", "12"),
            make_pin("tri_state", 10.16, -10.16, 180, 2.54, "4Y", "11"),
        ],
    ]


def make_tja1055():
    """NXP TJA1055T/3/1J 125 kbps Fault-Tolerant ISO 11898-3 CAN-IHS Transceiver (3.3V open-drain RXD, SOIC-14)."""
    return [
        "symbol",
        quote("TJA1055T_3"),
        ["pin_names", ["offset", "1.016"]],
        ["exclude_from_sim", "no"],
        ["in_bom", "yes"],
        ["on_board", "yes"],
        ["property", quote("Reference"), quote("U"), ["at", "-10.16", "15.24", "0"], ["effects", ["font", ["size", "1.27", "1.27"]]]],
        ["property", quote("Value"), quote("TJA1055T/3/1J"), ["at", "2.54", "15.24", "0"], ["effects", ["font", ["size", "1.27", "1.27"]]]],
        ["property", quote("Footprint"), quote("Package_SO:SOIC-14_3.9x8.7mm_P1.27mm"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        ["property", quote("Datasheet"), quote("https://www.nxp.com/docs/en/data-sheet/TJA1055.pdf"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        ["property", quote("MPN"), quote("TJA1055T/3/1J"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        ["property", quote("LCSC"), quote("C2998207"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        [
            "symbol",
            quote("TJA1055T_3_0_1"),
            [
                "rectangle",
                ["start", "-12.7", "12.7"],
                ["end", "12.7", "-12.7"],
                ["stroke", ["width", "0.254"], ["type", "default"]],
                ["fill", ["type", "background"]],
            ],
        ],
        [
            "symbol",
            quote("TJA1055T_3_1_1"),
            make_pin("power_in", -5.08, 15.24, 270, 2.54, "BAT", "14"),
            make_pin("power_in", 0.0, 15.24, 270, 2.54, "VCC", "10"),
            make_pin("input", 5.08, 15.24, 270, 2.54, "WAKE", "7"),
            make_pin("power_in", 0.0, -15.24, 90, 2.54, "GND", "13"),
            make_pin("input", -15.24, 7.62, 0, 2.54, "TXD", "2"),
            make_pin("open_collector", -15.24, 5.08, 0, 2.54, "RXD", "3"),
            make_pin("input", -15.24, 0.0, 0, 2.54, "EN", "6"),
            make_pin("input", -15.24, -2.54, 0, 2.54, "~{STB}", "5"),
            make_pin("open_collector", -15.24, -7.62, 0, 2.54, "~{ERR}", "4"),
            make_pin("output", -15.24, -10.16, 0, 2.54, "INH", "1"),
            make_pin("bidirectional", 15.24, 7.62, 180, 2.54, "CANH", "11"),
            make_pin("passive", 15.24, 2.54, 180, 2.54, "RTH", "8"),
            make_pin("passive", 15.24, -2.54, 180, 2.54, "RTL", "9"),
            make_pin("bidirectional", 15.24, -7.62, 180, 2.54, "CANL", "12"),
        ],
    ]


def make_usblc6():
    """ST USBLC6-2SC6 USB 2.0 ESD protection array (SOT-23-6, widened body for readable pin names)."""
    return [
        "symbol",
        quote("USBLC6-2SC6"),
        ["pin_names", ["offset", "1.016"]],
        ["exclude_from_sim", "no"],
        ["in_bom", "yes"],
        ["on_board", "yes"],
        ["property", quote("Reference"), quote("D"), ["at", "-7.62", "8.89", "0"], ["effects", ["font", ["size", "1.27", "1.27"]]]],
        ["property", quote("Value"), quote("USBLC6-2SC6"), ["at", "2.54", "8.89", "0"], ["effects", ["font", ["size", "1.27", "1.27"]]]],
        ["property", quote("Footprint"), quote("Package_TO_SOT_SMD:SOT-23-6"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        ["property", quote("Datasheet"), quote("https://www.st.com/resource/en/datasheet/usblc6-2.pdf"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        ["property", quote("MPN"), quote("USBLC6-2SC6"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        ["property", quote("LCSC"), quote("C2827654"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        [
            "symbol",
            quote("USBLC6-2SC6_0_1"),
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
            quote("USBLC6-2SC6_1_1"),
            make_pin("bidirectional", -12.7, 2.54, 0, 2.54, "I/O1", "1"),
            make_pin("bidirectional", -12.7, -2.54, 0, 2.54, "I/O2", "3"),
            make_pin("bidirectional", 12.7, 2.54, 180, 2.54, "I/O1", "6"),
            make_pin("bidirectional", 12.7, -2.54, 180, 2.54, "I/O2", "4"),
            make_pin("power_in", 0.0, 10.16, 270, 2.54, "VBUS", "5"),
            make_pin("power_in", 0.0, -10.16, 90, 2.54, "GND", "2"),
        ],
    ]


def make_cj431():
    """JSCJ CJ431 Adjustable 2.495V Precision Shunt Regulator (SOT-23: 1=REF, 2=K, 3=A)."""
    return [
        "symbol",
        quote("CJ431"),
        ["pin_names", ["offset", "1.016"]],
        ["exclude_from_sim", "no"],
        ["in_bom", "yes"],
        ["on_board", "yes"],
        ["property", quote("Reference"), quote("U"), ["at", "-5.08", "6.35", "0"], ["effects", ["font", ["size", "1.27", "1.27"]]]],
        ["property", quote("Value"), quote("CJ431"), ["at", "2.54", "6.35", "0"], ["effects", ["font", ["size", "1.27", "1.27"]]]],
        ["property", quote("Footprint"), quote("Package_TO_SOT_SMD:SOT-23"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        ["property", quote("Datasheet"), quote("https://wmsc.lcsc.com/wmsc/upload/file/pdf/v1/lcsc/1810010511_JSCJ-CJ431_C3113.pdf"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        ["property", quote("MPN"), quote("CJ431"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        ["property", quote("LCSC"), quote("C3113"), ["at", "0", "0", "0"], ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]]],
        [
            "symbol",
            quote("CJ431_0_1"),
            [
                "rectangle",
                ["start", "-5.08", "5.08"],
                ["end", "5.08", "-5.08"],
                ["stroke", ["width", "0.254"], ["type", "default"]],
                ["fill", ["type", "background"]],
            ],
        ],
        [
            "symbol",
            quote("CJ431_1_1"),
            make_pin("input", -7.62, 0.0, 0, 2.54, "REF", "1"),
            make_pin("passive", 0.0, 7.62, 270, 2.54, "K", "2"),
            make_pin("passive", 0.0, -7.62, 90, 2.54, "A", "3"),
        ],
    ]


def make_ncv8402(cache: SymbolLibraryCache):
    """Clone AO3400A MOSFET graphics and remap pins to SOT-223 NCV8402A (1=G, 2=D/Tab, 3=S)."""
    sym = clone_symbol(
        cache,
        "Transistor_FET",
        "AO3400A",
        "NCV8402ASTT1G",
        "Package_TO_SOT_SMD:SOT-223-3_TabPin2",
        "NCV8402ASTT1G",
        "C77755",
        "https://www.onsemi.com/pdf/datasheet/ncv8402-d.pdf",
        desc="Self-Protected 42V 2A SmartFET Low-Side Driver w/ Thermal & Current Limit, SOT-223",
    )
    for sub in sym[2:]:
        if isinstance(sub, list) and sub and sub[0] == "symbol":
            for node in sub[2:]:
                if isinstance(node, list) and node and node[0] == "pin":
                    name_n = next((x for x in node if isinstance(x, list) and x[0] == "name"), None)
                    num_n = next((x for x in node if isinstance(x, list) and x[0] == "number"), None)
                    if name_n and num_n:
                        pname = unquote(name_n[1])
                        if pname == "D":
                            num_n[1] = quote("2")
                        elif pname == "S":
                            num_n[1] = quote("3")
    return sym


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
        make_tlv7011(),
        make_sn74ahct125(),
        make_tja1055(),
        make_usblc6(),
        make_cj431(),
        clone_symbol(
            cache,
            "Transistor_BJT",
            "Q_PNP_BCE",
            "BCP53-16",
            "Package_TO_SOT_SMD:SOT-223-3_TabPin2",
            "BCP53-16",
            "C148109",
            "https://wmsc.lcsc.com/wmsc/upload/file/pdf/v2/lcsc/2304140030_JSCJ-BCP53-16_C148109.pdf",
            desc="80V 1A Medium Power PNP Shunt Transistor, SOT-223 (1=B, 2=C/Tab, 3=E)",
        ),
        make_ncv8402(cache),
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
            "SM8S28CA",
            "switchbot:D_DO-218AB_SM8S",
            "SM8S28CA",
            "C2886273",
            "https://wmsc.lcsc.com/wmsc/upload/file/pdf/v2/lcsc/2312271608_Liown-SM8S28CA_C2990550.pdf",
        ),
        clone_symbol(
            cache,
            "Diode",
            "SMAJ24CA",
            "SMAJ28CA",
            "Diode_SMD:D_SMA",
            "SMAJ28CA",
            "C19077546",
            "https://www.littelfuse.com/assetdocs/littelfuse-tvs-diode-smaj-datasheet?assetguid=48777092-d430-4526-aa21-6c4ec41c9c64",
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
