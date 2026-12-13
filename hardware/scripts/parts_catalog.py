#!/usr/bin/env python3
"""Canonical live-verified BOM, LCSC part numbers, and assembly metadata for SwitchBot v1.0 Rev C."""

from __future__ import annotations
import re
from pathlib import Path
from typing import Any, Dict, List, Tuple

HW_DIR = Path(__file__).resolve().parent.parent
PCB_PATH = HW_DIR / "switchbot.kicad_pcb"

# Maps schematic/PCB Value -> {comment, lcsc, mpn, mfr, assembly, pkg_hint, match_tokens, notes}
# `assembly` values:
#   JLCPCB_BASIC    -> Placed by JLCPCB SMT (zero extended feeder fee)
#   JLCPCB_EXTENDED -> Placed by JLCPCB SMT (extended feeder)
#   HAND_GLOBAL     -> Hand-solder or JLCPCB Global Sourcing (excluded from Economic JLC SMD BOM/CPL)
#   DNP_HAND        -> THT mechanical/terminal fitted manually (excluded from JLC SMD BOM/CPL)
VALUE_CATALOG: Dict[str, Dict[str, Any]] = {
    # --- ICs & Active Semiconductors ---
    "ESP32-S3-WROOM-1-N8": {
        "comment": "ESP32-S3-WROOM-1-N8",
        "lcsc": "C2913198",
        "mpn": "ESP32-S3-WROOM-1-N8",
        "mfr": "Espressif Systems",
        "assembly": "HAND_GLOBAL",
        "pkg_hint": "25.5x18",
        "notes": "Hand-solder on Economic PCBA (drop-in compatible w/ N16R8)",
    },
    "LMR36520ADDAR": {
        "comment": "LMR36520ADDAR",
        "lcsc": "C2879422",
        "mpn": "LMR36520ADDAR",
        "mfr": "Texas Instruments",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "SOPowerPAD-8",
        "notes": "U2 65V->5V_SYS always-on primary buck (feeds TCAN1044 + TLV62569 3V3 buck + AHCT1G125)",
    },
    "TLV62569DBVR": {
        "comment": "TLV62569DBVR",
        "lcsc": "C141836",
        "mpn": "TLV62569DBVR",
        "mfr": "Texas Instruments",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "SOT-23-5",
        "notes": "U3 2A 5V->3.3V synchronous buck (powered from 5V_SYS / USB_VBUS SS34 OR)",
    },
    "MCP6541T-I/OT": {
        "comment": "MCP6541T-I/OT",
        "lcsc": "C80839",
        "mpn": "MCP6541T-I/OT",
        "mfr": "Microchip",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "SOT-23-5",
        "notes": "U25 600nA micropower push-pull comparator for deep-sleep GND-switch wake",
    },
    "TCAN1044VDRQ1": {
        "comment": "TCAN1044VDRQ1",
        "lcsc": "C1852061",
        "mpn": "TCAN1044VDRQ1",
        "mfr": "Texas Instruments",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "SOIC-8",
        "notes": "125 kbps Jeep JK CAN-IHS transceiver w/ VIO & WUP",
    },
    "CD74HC4051M96": {
        "comment": "CD74HC4051M96",
        "lcsc": "C132065",
        "mpn": "CD74HC4051M96",
        "mfr": "Texas Instruments",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "SOIC-16",
        "notes": "U15 8-ch input ADC mux",
    },
    "SN74AHCT1G125DBVR": {
        "comment": "SN74AHCT1G125DBVR",
        "lcsc": "C7484",
        "mpn": "SN74AHCT1G125DBVR",
        "mfr": "Texas Instruments",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "SOT-23-5",
        "notes": "5V TTL-to-CMOS level-shift buffers for ADDR_LED1/2 data (U19-U20)",
    },
    "CJ2310": {
        "comment": "CJ2310",
        "lcsc": "C75882",
        "mpn": "CJ2310",
        "mfr": "Jiangsu Changjing (JSCJ)",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "SOT-23",
        "notes": "60V 3A logic-level N-CH MOSFET (OUT1-10 low-side drivers + Q12 RGB OE shifter)",
    },
    "AO3401A": {
        "comment": "AO3401A",
        "lcsc": "C15127",
        "mpn": "AO3401A",
        "mfr": "Alpha & Omega",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "SOT-23",
        "notes": "-30V -4A P-CH high-side switch Q11 for sleep-cutoff V_3V3_BIAS rail",
    },
    # --- Diodes & Transient Protection ---
    "SMDJ24CA": {
        "comment": "SMDJ24CA",
        "lcsc": "C284061",
        "mpn": "SMDJ24CA",
        "mfr": "DOWO / Littelfuse",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "SMC",
        "notes": "3kW 24V bidirectional automotive load-dump TVS",
    },
    "SMAJ33A": {
        "comment": "SMAJ33A",
        "lcsc": "C223988",
        "mpn": "SMAJ33A",
        "mfr": "Littelfuse",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "SMA",
        "notes": "400W 33V standoff unidirectional inductive-kick clamp to GND (OUT1-10)",
    },
    "SMAJ24CA": {
        "comment": "SMAJ24CA",
        "lcsc": "C113963",
        "mpn": "SMAJ24CA",
        "mfr": "Brightking / Littelfuse",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "SMA",
        "notes": "400W 24V bidirectional TVS (IN1-IN8 + IGN)",
    },
    "1N4148WS": {
        "comment": "1N4148WS",
        "lcsc": "C2128",
        "mpn": "1N4148WS",
        "mfr": "Jiangsu Changjing (CJT)",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "SOD-323",
        "notes": "100V signal diode (8x input wake OR diodes, Basic)",
    },
    "SS8550": {
        "comment": "SS8550",
        "lcsc": "C8542",
        "mpn": "SS8550",
        "mfr": "Jiangsu Changjing (JSCJ)",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "SOT-23",
        "notes": "-25V -1.5A PNP BJT common-base active clamp Q13 for V_ADC_CLAMP (Basic)",
    },
    "BAT54S": {
        "comment": "BAT54S",
        "lcsc": "C408389",
        "mpn": "BAT54S",
        "mfr": "MDD",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "SOT-23",
        "notes": "30V 200mA dual series Schottky clamp to V_ADC_CLAMP/+3V3/GND (Extended)",
    },
    "USBLC6-2SC6": {
        "comment": "USBLC6-2SC6",
        "lcsc": "C2827654",
        "mpn": "USBLC6-2SC6",
        "mfr": "Tech Public / ST",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "SOT-23-6",
        "notes": "ESD protection array (D14 USB 2.0 + D12 ADDR_RGB1/2 data)",
    },
    "PESD2CAN": {
        "comment": "PESD2CAN",
        "lcsc": "C284078",
        "mpn": "PESD2CAN",
        "mfr": "DOWO / Nexperia",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "SOT-23",
        "notes": "Dual bidirectional CAN-IHS bus ESD protection",
    },
    "BAV99": {
        "comment": "BAV99,215",
        "lcsc": "C2500",
        "mpn": "BAV99,215",
        "mfr": "Jiangsu Changjing / Nexperia",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "SOT-23",
        "notes": "100V dual series low-leakage clamp diodes to +3V3/GND (Basic)",
    },
    "SS36": {
        "comment": "SS36C",
        "lcsc": "C16237",
        "mpn": "SS36C",
        "mfr": "MDD",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "SMC",
        "notes": "60V 3A SMC Schottky (D31 logic input reverse-polarity protection)",
    },
    "SS34": {
        "comment": "SS34",
        "lcsc": "C8678",
        "mpn": "SS34",
        "mfr": "MDD / Shikues",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "SMA",
        "notes": "40V 3A SMA Schottky (5V_SYS + USB_VBUS power OR-ing into 3.3V TLV62569DBVR, Basic)",
    },
    # --- Fuses, Inductors, Choke, NTC, Switches, SMD USB-C ---
    "2A_63V_FUSE": {
        "comment": "0466002.NRHF",
        "lcsc": "C3105",
        "mpn": "0466002.NRHF",
        "mfr": "Littelfuse",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "1206",
        "notes": "2A 63V fast-acting 1206 SMD fuse (F1 logic rail protection)",
    },
    "SM04B-SRSS-TB": {
        "comment": "SM04B-SRSS-TB",
        "lcsc": "C160404",
        "mpn": "SM04B-SRSS-TB(LF)(SN)",
        "mfr": "JST",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "1x04 P1.00mm",
        "notes": "Qwiic / STEMMA-QT 3.3V I2C 4-pin horizontal SMT connector (J17)",
    },
    "10uH_3.5A": {
        "comment": "SWPA6045S100MT",
        "lcsc": "C79272",
        "mpn": "SWPA6045S100MT",
        "mfr": "Sunlord",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "6x6",
        "notes": "10uH 2.45A/3.5A shielded power inductor for U2 LMR36520 5V buck",
    },
    "2.2uH_3.2A": {
        "comment": "SWPA4018S2R2MT",
        "lcsc": "C50543",
        "mpn": "SWPA4018S2R2MT",
        "mfr": "Sunlord",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "4x4",
        "notes": "2.2uH 1.65A/3.2A shielded power inductor for U3 TLV62569 3.3V buck",
    },
    "ACT45B-510": {
        "comment": "ACT45B-510-2P-TL003",
        "lcsc": "C76584",
        "mpn": "ACT45B-510-2P-TL003",
        "mfr": "TDK",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "4.5x3.2",
        "notes": "CAN-IHS 51uH common-mode choke",
    },
    "10k_NTC": {
        "comment": "NCP21XV103J03RA",
        "lcsc": "C73681",
        "mpn": "NCP21XV103J03RA",
        "mfr": "Murata",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "0805",
        "notes": "10k 3950K 0805 board ambient NTC thermistor",
    },
    "TYPE-C-31-M-12": {
        "comment": "TYPE-C-31-M-12",
        "lcsc": "C165948",
        "mpn": "TYPE-C-31-M-12",
        "mfr": "Korean Hroparts Elec",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "16P",
        "notes": "JLCPCB-placed SMD USB-C receptacle (bench flash & serial)",
    },
    "BOOT": {
        "comment": "TS-1187A-B-A-B",
        "lcsc": "C318884",
        "mpn": "TS-1187A-B-A-B",
        "mfr": "XKB Connection",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "5.1x5.1",
        "notes": "ESP32-S3 manual BOOT button (Basic)",
    },
    "RESET": {
        "comment": "TS-1187A-B-A-B",
        "lcsc": "C318884",
        "mpn": "TS-1187A-B-A-B",
        "mfr": "XKB Connection",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "5.1x5.1",
        "notes": "ESP32-S3 manual RESET button (Basic)",
    },
    # --- Capacitors (All MLCCs verified JLCPCB Basic) ---
    "100uF_50V": {
        "comment": "100uF 50V MVK50VC100M8*10",
        "lcsc": "C346970",
        "mpn": "MVK50VC100M8*10_8.0TP",
        "mfr": "SamYoung",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "D8xL10",
        "notes": "Bulk automotive 12V input electrolytic cap",
    },
    "10uF_50V": {
        "comment": "10uF 50V",
        "lcsc": "C13585",
        "mpn": "CL31A106KBHNNNE",
        "mfr": "Samsung",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "1206",
        "match_tokens": ["10uF", "50V"],
        "notes": "Buck input bulk caps (1206 X5R 50V)",
    },
    "100nF_50V": {
        "comment": "100nF 50V",
        "lcsc": "C14663",
        "mpn": "CC0603KRX7R9BB104",
        "mfr": "Yageo",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["100nF", "50V", "X7R"],
    },
    "100nF_25V": {
        "comment": "100nF 50V",
        "lcsc": "C14663",
        "mpn": "CC0603KRX7R9BB104",
        "mfr": "Yageo",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["100nF", "50V", "X7R"],
    },
    "100nF_16V": {
        "comment": "100nF 50V",
        "lcsc": "C14663",
        "mpn": "CC0603KRX7R9BB104",
        "mfr": "Yageo",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["100nF", "50V", "X7R"],
    },
    "100nF": {
        "comment": "100nF 50V",
        "lcsc": "C14663",
        "mpn": "CC0603KRX7R9BB104",
        "mfr": "Yageo",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["100nF", "50V", "X7R"],
    },
    "1uF_16V": {
        "comment": "1uF 50V",
        "lcsc": "C15849",
        "mpn": "CL10A105KB8NNNC",
        "mfr": "Samsung",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["1uF", "50V"],
    },
    "1uF": {
        "comment": "1uF 50V",
        "lcsc": "C15849",
        "mpn": "CL10A105KB8NNNC",
        "mfr": "Samsung",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["1uF", "50V"],
    },
    "10uF_16V": {
        "comment": "10uF 25V",
        "lcsc": "C15850",
        "mpn": "CL21A106KAYNNNE",
        "mfr": "Samsung",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0805",
        "match_tokens": ["10uF", "25V"],
    },
    "22uF_16V": {
        "comment": "22uF 25V",
        "lcsc": "C45783",
        "mpn": "CL21A226MAQNNNE",
        "mfr": "Samsung",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0805",
        "match_tokens": ["22uF", "25V"],
    },
    "10nF": {
        "comment": "10nF 50V",
        "lcsc": "C57112",
        "mpn": "0603B103K500NT",
        "mfr": "FH",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["10nF", "50V", "X7R"],
    },
    "4.7nF": {
        "comment": "4.7nF 50V",
        "lcsc": "C53987",
        "mpn": "0603B472K500NT",
        "mfr": "FH",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["4.7nF", "50V", "X7R"],
    },
    # --- Resistors (100% JLCPCB Basic) ---
    "1M_1%": {
        "comment": "1M 1%",
        "lcsc": "C22935",
        "mpn": "0603WAF1004T5E",
        "mfr": "UNI-ROYAL",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["1MΩ", "±1%"],
    },
    "680k_1%": {
        "comment": "680k 1%",
        "lcsc": "C25822",
        "mpn": "0603WAF6803T5E",
        "mfr": "UNI-ROYAL",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["680kΩ", "±1%"],
    },
    "470k_1%": {
        "comment": "470k 1%",
        "lcsc": "C23178",
        "mpn": "0603WAF4703T5E",
        "mfr": "UNI-ROYAL",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["470kΩ", "±1%"],
    },
    "100k_1%": {
        "comment": "100k 1%",
        "lcsc": "C25803",
        "mpn": "0603WAF1003T5E",
        "mfr": "UNI-ROYAL",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["100kΩ", "±1%"],
    },
    "100k": {
        "comment": "100k 1%",
        "lcsc": "C25803",
        "mpn": "0603WAF1003T5E",
        "mfr": "UNI-ROYAL",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["100kΩ", "±1%"],
    },
    "47k_1%": {
        "comment": "47k 1%",
        "lcsc": "C25819",
        "mpn": "0603WAF4702T5E",
        "mfr": "UNI-ROYAL",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["47kΩ", "±1%"],
    },
    "47k": {
        "comment": "47k 1%",
        "lcsc": "C25819",
        "mpn": "0603WAF4702T5E",
        "mfr": "UNI-ROYAL",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["47kΩ", "±1%"],
    },
    "33k_1%": {
        "comment": "33k 1%",
        "lcsc": "C4216",
        "mpn": "0603WAF3302T5E",
        "mfr": "UNI-ROYAL",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["33kΩ", "±1%"],
    },
    "24k_1%": {
        "comment": "24k 1%",
        "lcsc": "C23352",
        "mpn": "0603WAF2402T5E",
        "mfr": "UNI-ROYAL",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["24kΩ", "±1%"],
        "notes": "5V_SYS buck FB divider (100k/24k -> 5.17V nominal, Basic)",
    },
    "22k_1%": {
        "comment": "22k 1%",
        "lcsc": "C31850",
        "mpn": "0603WAF2202T5E",
        "mfr": "UNI-ROYAL",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["22kΩ", "±1%"],
    },
    "15k": {
        "comment": "15k 1%",
        "lcsc": "C22809",
        "mpn": "0603WAF1502T5E",
        "mfr": "UNI-ROYAL",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["15kΩ", "±1%"],
    },
    "10k_1%": {
        "comment": "10k 1%",
        "lcsc": "C25804",
        "mpn": "0603WAF1002T5E",
        "mfr": "UNI-ROYAL",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["10kΩ", "±1%"],
    },
    "10k": {
        "comment": "10k 1%",
        "lcsc": "C25804",
        "mpn": "0603WAF1002T5E",
        "mfr": "UNI-ROYAL",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["10kΩ", "±1%"],
    },
    "5.1k": {
        "comment": "5.1k 1%",
        "lcsc": "C23186",
        "mpn": "0603WAF5101T5E",
        "mfr": "UNI-ROYAL",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["5.1kΩ", "±1%"],
    },
    "4.7k": {
        "comment": "4.7k 1%",
        "lcsc": "C23162",
        "mpn": "0603WAF4701T5E",
        "mfr": "UNI-ROYAL",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["4.7kΩ", "±1%"],
        "notes": "Qwiic I2C SDA/SCL pull-ups (R36/R37)",
    },
    "1.2k_1%": {
        "comment": "1.2k 1%",
        "lcsc": "C22765",
        "mpn": "0603WAF1201T5E",
        "mfr": "UNI-ROYAL",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["1.2kΩ", "±1%"],
    },
    "1k": {
        "comment": "1k 1%",
        "lcsc": "C21190",
        "mpn": "0603WAF1001T5E",
        "mfr": "UNI-ROYAL",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["1kΩ", "±1%"],
    },
    "330": {
        "comment": "330R 1%",
        "lcsc": "C23138",
        "mpn": "0603WAF3300T5E",
        "mfr": "UNI-ROYAL",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["330Ω", "±1%"],
    },
    "100": {
        "comment": "100R 1%",
        "lcsc": "C22775",
        "mpn": "0603WAF1000T5E",
        "mfr": "UNI-ROYAL",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["100Ω", "±1%"],
    },
    "62_1%": {
        "comment": "62R 1%",
        "lcsc": "C23222",
        "mpn": "0603WAF620JT5E",
        "mfr": "UNI-ROYAL",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "0603",
        "match_tokens": ["62Ω", "±1%"],
        "notes": "CAN split termination (2x 62R = 124R, ISO 11898 108-132R, Extended)",
    },
    "150": {
        "comment": "150R 0805 1%",
        "lcsc": "C17471",
        "mpn": "0805W8F1500T5E",
        "mfr": "UNI-ROYAL",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0805",
        "match_tokens": ["150Ω", "±1%"],
        "notes": "PROFET GND reverse-polarity resistor",
    },
}

LED_COLORS: Dict[str, Dict[str, Any]] = {
    "GREEN": {
        "comment": "LED 0805 Green (KT-0805G)",
        "lcsc": "C2297",
        "mpn": "KT-0805G",
        "mfr": "KENTO",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0805",
        "notes": "PWR_GREEN, SYS_CAN_GRN, OUT1-10_ON_GRN",
    },
    "RED": {
        "comment": "LED 0805 Red (NCD0805R1)",
        "lcsc": "C84256",
        "mpn": "NCD0805R1",
        "mfr": "NCD",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0805",
        "notes": "SYS_FLT_RED",
    },
    "BLUE": {
        "comment": "LED 0805 Amber/Yellow (KT-0805Y)",
        "lcsc": "C2296",
        "mpn": "KT-0805Y",
        "mfr": "KENTO",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0805",
        "notes": "SYS_HB_BLU status LED (Basic Amber to save $3 fee; drop-in C2293 Blue optional)",
    },
}

THT_CONNECTOR_CATALOG: Dict[str, Dict[str, str]] = {
    "PWR_12V_IN": {
        "mpn": "1803439 (MCV 1,5/ 3-G-3,81) + 1803581 plug",
        "mfr": "Phoenix Contact",
        "notes": "3-pos 3.81mm vertical pluggable logic +12V / GND power header",
    },
    "OUT_CH1_5_RTMR1": {
        "mpn": "1803468 (MCV 1,5/ 6-G-3,81) + 1803617 plug",
        "mfr": "Phoenix Contact",
        "notes": "6-pos 3.81mm vertical pluggable low-side outputs CH1-5 + GND (RTMR #1 / PWM)",
    },
    "OUT_CH6_10_RTMR2": {
        "mpn": "1803468 (MCV 1,5/ 6-G-3,81) + 1803617 plug",
        "mfr": "Phoenix Contact",
        "notes": "6-pos 3.81mm vertical pluggable low-side outputs CH6-10 + GND (RTMR #2 / 12V RGBW)",
    },
    "INPUTS_KAC001_IGN": {
        "mpn": "1803507 (MCV 1,5/10-G-3,81) + 1803659 plug",
        "mfr": "Phoenix Contact",
        "notes": "10-pos 3.81mm vertical pluggable universal input 1-8 + IGN + GND",
    },
    "CAN_IHS_BUS": {
        "mpn": "1803439 (MCV 1,5/ 3-G-3,81) + 1803581 plug",
        "mfr": "Phoenix Contact",
        "notes": "3-pos 3.81mm vertical pluggable Jeep JK CAN-IHS bus tap (H/L/G)",
    },
    "ADDR_RGB_DATA": {
        "mpn": "1803442 (MCV 1,5/ 4-G-3,81) + 1803594 plug",
        "mfr": "Phoenix Contact",
        "notes": "4-pos 3.81mm vertical pluggable dual 5V addressable LED data (D1/G/D2/G)",
    },
    "CAN_TERM": {
        "mpn": "67996-104HLF + 2x 881545-2 shunt",
        "mfr": "Amphenol / TE",
        "notes": "2x2-pin 2.54mm symmetric CAN split-termination jumper (OPEN by default)",
    },
}


def ref_sort_key(ref: str) -> Tuple[str, int]:
    m = re.match(r"^([A-Za-z_]+)(\d+)$", ref)
    return (m.group(1), int(m.group(2))) if m else (ref, 0)


def lookup_component(ref: str, val: str, fp: str) -> Dict[str, Any]:
    fp_short = fp.split(":", 1)[-1]
    if val in VALUE_CATALOG:
        info = dict(VALUE_CATALOG[val])
        info.setdefault("match_tokens", [])
        info.setdefault("pkg_hint", "")
        info.setdefault("notes", "")
        info["footprint"] = fp_short
        return info
    if ref.startswith("LED"):
        if val.endswith(("_GREEN", "_GRN")):
            color = "GREEN"
        elif val.endswith("_RED"):
            color = "RED"
        elif val.endswith("_BLU"):
            color = "BLUE"
        else:
            raise KeyError(f"Unknown LED color value: {ref}={val}")
        info = dict(LED_COLORS[color])
        info["match_tokens"] = []
        info["footprint"] = fp_short
        return info
    if val in THT_CONNECTOR_CATALOG or ref.startswith(("J", "JP")):
        tht = THT_CONNECTOR_CATALOG.get(val, {"mpn": val, "mfr": "Generic", "notes": "THT hand-solder"})
        return {
            "comment": val,
            "lcsc": "N/A",
            "mpn": tht["mpn"],
            "mfr": tht["mfr"],
            "assembly": "DNP_HAND",
            "pkg_hint": "",
            "match_tokens": [],
            "notes": tht["notes"],
            "footprint": fp_short,
        }
    raise KeyError(f"Unmapped component in parts_catalog.py: ref={ref} val={val} fp={fp}")


def iter_board_components(pcb_path: Path = PCB_PATH) -> List[Dict[str, Any]]:
    txt = pcb_path.read_text(encoding="utf-8")
    blocks = re.split(r"(?=\n\t\(footprint )", txt)[1:]
    items: List[Dict[str, Any]] = []
    for b in blocks:
        fp = re.search(r'\(footprint "([^"]+)"', b).group(1)
        ref = re.search(r'\(property "Reference" "([^"]+)"', b).group(1)
        val = re.search(r'\(property "Value" "([^"]+)"', b).group(1)
        if ref.startswith("H"):
            continue
        meta = lookup_component(ref, val, fp)
        meta["ref"] = ref
        meta["value"] = val
        items.append(meta)
    assert len(items) > 0, "No board components found in PCB"
    return sorted(items, key=lambda x: ref_sort_key(x["ref"]))


def get_catalog_groups(pcb_path: Path = PCB_PATH) -> List[Dict[str, Any]]:
    """Group components by (comment, footprint, lcsc, assembly) for BOM & partcheck."""
    groups: Dict[Tuple[str, str, str, str], Dict[str, Any]] = {}
    for item in iter_board_components(pcb_path):
        key = (item["comment"], item["footprint"], item["lcsc"], item["assembly"])
        if key not in groups:
            g = dict(item)
            g["refs"] = []
            g["_notes"] = []
            groups[key] = g
        groups[key]["refs"].append(item["ref"])
        note = item.get("notes", "").strip()
        if note and note not in groups[key]["_notes"]:
            groups[key]["_notes"].append(note)

    result = []
    for g in groups.values():
        g["refs"].sort(key=ref_sort_key)
        g["notes"] = "; ".join(g.pop("_notes"))
        result.append(g)
    result.sort(key=lambda g: ref_sort_key(g["refs"][0]))
    return result
