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
        "notes": "Hand-solder on Economic PCBA (-40..+85C; do NOT use +65C-rated N16R8 in vehicle dash)",
    },
    "LMR36520ADDAR": {
        "comment": "LMR36520ADDAR",
        "lcsc": "C2879422",
        "mpn": "LMR36520ADDAR",
        "mfr": "Texas Instruments",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "SOPowerPAD-8",
        "notes": "U2 65V->5.00V always-on primary buck (feeds TJA1055T/3 + TLV62569 3V3 buck + SN74AHCT125DR)",
    },
    "TLV62569DBVR": {
        "comment": "TLV62569DBVR",
        "lcsc": "C141836",
        "mpn": "TLV62569DBVR",
        "mfr": "Texas Instruments",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "SOT-23-5",
        "notes": "U3 2A 5V->3.33V synchronous buck (powered from 5V_SYS / USB_VBUS SS34 OR)",
    },
    "TJA1055T/3/1J": {
        "comment": "TJA1055T/3/1J",
        "lcsc": "C2998207",
        "mpn": "TJA1055T/3/1J",
        "mfr": "NXP",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "SOIC-14",
        "notes": "125 kbps Jeep JK ISO 11898-3 fault-tolerant CAN-IHS transceiver w/ 3.3V open-drain RXD",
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
    "SN74AHCT125DR": {
        "comment": "SN74AHCT125DR",
        "lcsc": "C155176",
        "mpn": "SN74AHCT125DR",
        "mfr": "Texas Instruments",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "SOIC-14",
        "notes": "Quad 5V TTL-to-CMOS level-shift buffers (U16-U18 OUT1-OUT10; U19 CAN_TX/CAN_EN & RGB_D1/D2)",
    },
    "NCV8402ASTT1G": {
        "comment": "NCV8402ASTT1G",
        "lcsc": "C77755",
        "mpn": "NCV8402ASTT1G",
        "mfr": "onsemi",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "SOT-223",
        "notes": "42V 2A AEC-Q100 self-protected SmartFET low-side drivers Q1-Q10 (thermal + current limit + active clamp)",
    },
    "BCP53-16": {
        "comment": "BCP53-16",
        "lcsc": "C148109",
        "mpn": "BCP53-16",
        "mfr": "Jiangsu Changjing (JSCJ)",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "SOT-223",
        "notes": "80V 1A PNP active shunt transistor Q16 on V_RGB_CLAMP (Tab=Collector to GND)",
    },
    "CJ431": {
        "comment": "CJ431",
        "lcsc": "C3113",
        "mpn": "CJ431",
        "mfr": "Jiangsu Changjing (JSCJ)",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "SOT-23",
        "notes": "2.495V precision shunt regulator U20 holding V_RGB_CLAMP = 4.60V (10k/12k, Basic)",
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
    "SM8S28CA": {
        "comment": "SM8S28CA",
        "lcsc": "C2886273",
        "mpn": "SM8S28CA",
        "mfr": "DOWO",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "DO-218AB",
        "notes": "6.6kW 28V bidirectional DO-218AB ISO 16750-2 400ms automotive load-dump TVS (before F1)",
    },
    "SMAJ28CA": {
        "comment": "SMAJ28CA",
        "lcsc": "C19077546",
        "mpn": "SMAJ28CA",
        "mfr": "DOWO / Littelfuse",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "SMA",
        "notes": "400W 28V bidirectional TVS after 1k 1206 surge resistors (IN1-IN8 + IGN)",
    },
    "SMBJ6.0A": {
        "comment": "SMBJ6.0A",
        "lcsc": "C113976",
        "mpn": "SMBJ6.0A",
        "mfr": "MDD",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "SMB",
        "notes": "6.0V 600W unidirectional SMB ESD/fast-surge TVS (D12 V_RGB_CLAMP; paired w/ 4.60V CJ431+BCP53 active shunt)",
    },
    "PESD2CAN": {
        "comment": "PESD2CAN,215",
        "lcsc": "C75176",
        "mpn": "PESD2CAN,215",
        "mfr": "Nexperia",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "SOT-23",
        "notes": "24V automotive bidirectional CAN bus ESD protection array (D15 at J12, IEC 61000-4-2 +/-30kV)",
    },
    "SS8550": {
        "comment": "SS8550",
        "lcsc": "C8542",
        "mpn": "SS8550",
        "mfr": "Jiangsu Changjing (JSCJ)",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "SOT-23",
        "notes": "-25V -1.5A PNP BJT matched active clamp Q13/Q15 for V_ADC_CLAMP (Basic)",
    },
    "SS8050": {
        "comment": "SS8050",
        "lcsc": "C2150",
        "mpn": "SS8050",
        "mfr": "Jiangsu Changjing (JSCJ)",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "SOT-23",
        "notes": "25V 1.5A NPN BJT shunt driver Q14 + Q12 RGB OE shifter (Basic)",
    },
    "USBLC6-2SC6": {
        "comment": "USBLC6-2SC6",
        "lcsc": "C2827654",
        "mpn": "USBLC6-2SC6",
        "mfr": "Tech Public / ST",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "SOT-23-6",
        "notes": "USB 2.0 ESD protection array (D14 only; J13 5V RGB uses 4x US1M + 4.60V shunt + SMBJ6.0A D12)",
    },
    "BAV99": {
        "comment": "BAV99,215",
        "lcsc": "C2500",
        "mpn": "BAV99,215",
        "mfr": "Jiangsu Changjing / Nexperia",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "SOT-23",
        "notes": "100V dual series low-leakage (<50nA @ 85C) clamp diodes to V_ADC_CLAMP/+3V3/GND (Basic)",
    },
    "US1M": {
        "comment": "US1M",
        "lcsc": "C412437",
        "mpn": "US1M",
        "mfr": "MDD",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "SMA",
        "notes": "1000V 1A (30A I_FSM) fast-recovery SMA clamp diodes (D70-D73 RGB short-to-battery clamps, Basic)",
    },
    "B360A-13-F": {
        "comment": "B360A-13-F",
        "lcsc": "C94193",
        "mpn": "B360A-13-F",
        "mfr": "Diodes Incorporated",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "SMA",
        "notes": "60V 3A -55..+150C SMA Schottky reverse-battery diode (D31, Vf~0.45V @ 0.5A for 6V cold-crank headroom)",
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
    # --- Fuses, Inductors, Choke, Switches, SMD USB-C ---
    "1.5A_60V_PTC": {
        "comment": "BSMD2920-150-60V",
        "lcsc": "C48391380",
        "mpn": "BSMD2920-150-60V",
        "mfr": "BHFUSE",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "2920",
        "notes": "1.5A hold (0.74A @ 85C) / 3.0A trip 60V 2920 resettable PTC fuse (F1 self-recovering logic protection)",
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
    "50mA_60V_PTC": {
        "comment": "SMD1206P005TF",
        "lcsc": "C20797",
        "mpn": "SMD1206P005TF",
        "mfr": "Ruilon /BOURNS",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "1206",
        "notes": "50mA hold / 100mA trip 60V resettable 1206 PTC (F2, F3 short-proof 5V RGB port protection)",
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
    # --- Capacitors (All 125C X7R / C0G: zero X5R or wet aluminum electrolytics) ---
    "10uF_50V_X7R": {
        "comment": "10uF 50V X7R",
        "lcsc": "C89632",
        "mpn": "CL31B106KBHNNNE",
        "mfr": "Samsung",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "1206",
        "match_tokens": ["10uF", "50V", "X7R"],
        "notes": "1206 125C X7R buck bulk & filter caps (replaces X5R & wet aluminum electrolytic C1)",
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
    "1uF_50V_X7R": {
        "comment": "1uF 50V X7R",
        "lcsc": "C28323",
        "mpn": "CL21B105KBFNNNE",
        "mfr": "Samsung",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0805",
        "match_tokens": ["1uF", "50V", "X7R"],
        "notes": "0805 125C X7R U2 VCC & ESP32 EN bypass (Basic)",
    },
    "100pF_50V": {
        "comment": "100pF 50V C0G",
        "lcsc": "C14858",
        "mpn": "CL10C101JB8NNNC",
        "mfr": "Samsung",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["100pF", "50V", "C0G"],
        "notes": "CAN-IHS bus EMI filter caps to GND (Basic)",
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
        "assembly": "JLCPCB_EXTENDED",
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
    "120k_1%": {
        "comment": "120k 1%",
        "lcsc": "C25808",
        "mpn": "0603WAF1203T5E",
        "mfr": "UNI-ROYAL",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["120kΩ", "±1%"],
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
    "68k_1%": {
        "comment": "68k 1%",
        "lcsc": "C23231",
        "mpn": "0603WAF6802T5E",
        "mfr": "UNI-ROYAL",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["68kΩ", "±1%"],
    },
    "68k": {
        "comment": "68k 1%",
        "lcsc": "C23231",
        "mpn": "0603WAF6802T5E",
        "mfr": "UNI-ROYAL",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["68kΩ", "±1%"],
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
    "30k_1%": {
        "comment": "30k 1%",
        "lcsc": "C22984",
        "mpn": "0603WAF3002T5E",
        "mfr": "UNI-ROYAL",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["30kΩ", "±1%"],
        "notes": "U2 5.000V buck FB divider (120k/30k, Basic)",
    },
    "24k_1%": {
        "comment": "24k 1%",
        "lcsc": "C23352",
        "mpn": "0603WAF2402T5E",
        "mfr": "UNI-ROYAL",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["24kΩ", "±1%"],
        "notes": "Active ADC clamp divider (24k/100k -> 2.81V V_ADC_CLAMP, Basic)",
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
    "12k_1%": {
        "comment": "12k 1%",
        "lcsc": "C22790",
        "mpn": "0603WAF1202T5E",
        "mfr": "UNI-ROYAL",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["12kΩ", "±1%"],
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
    "1k_1206": {
        "comment": "1k 1206 1%",
        "lcsc": "C4410",
        "mpn": "1206W4F1001T5E",
        "mfr": "UNI-ROYAL",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "1206",
        "match_tokens": ["1kΩ", "±1%"],
        "notes": "0.25W 200V surge/short-current limiter (IN1-8 + IGN, Basic)",
    },
    "300_1206": {
        "comment": "300R 1206 1%",
        "lcsc": "C17887",
        "mpn": "1206W4F3000T5E",
        "mfr": "UNI-ROYAL",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "1206",
        "match_tokens": ["300Ω", "±1%"],
        "notes": "0.25W 200V short-circuit fault limiter in series w/ 100R 1206 (400R total) on 5V RGB outputs (Basic)",
    },
    "100_1206": {
        "comment": "100R 1206 1%",
        "lcsc": "C17901",
        "mpn": "1206W4F1000T5E",
        "mfr": "UNI-ROYAL",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "1206",
        "match_tokens": ["100Ω", "±1%"],
        "notes": "0.25W 200V short-circuit fault limiter in series w/ 300R 1206 (400R total) on 5V RGB outputs (Basic)",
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
}

LED_COLORS: Dict[str, Dict[str, Any]] = {
    "GREEN": {
        "comment": "LED 0805 Green (KT-0805G)",
        "lcsc": "C2297",
        "mpn": "KT-0805G",
        "mfr": "KENTO",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0805",
        "notes": "OUT1-10_ON_GRN channel status LEDs",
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
    "AMBER": {
        "comment": "LED 0805 Amber/Yellow (KT-0805Y)",
        "lcsc": "C2296",
        "mpn": "KT-0805Y",
        "mfr": "KENTO",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0805",
        "notes": "SYS_HB_AMB heartbeat status LED",
    },
    "SIDE_GREEN": {
        "comment": "LED Side-View Green (APA1606MGC)",
        "lcsc": "C5879014",
        "mpn": "APA1606MGC",
        "mfr": "Kingbright",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "1.6x1.2",
        "notes": "PWR_GREEN & SYS_CAN_GRN right-angle side-emitting status LEDs (left edge beside USB-C)",
    },
    "SIDE_AMBER": {
        "comment": "LED Side-View Amber/Yellow (APA1606SYCK)",
        "lcsc": "C5878913",
        "mpn": "APA1606SYCK",
        "mfr": "Kingbright",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "1.6x1.2",
        "notes": "SYS_HB_AMB right-angle side-emitting heartbeat status LED (left edge beside USB-C)",
    },
}

THT_CONNECTOR_CATALOG: Dict[str, Dict[str, str]] = {
    "PWR_12V_IN": {
        "mpn": "43045-0222 + 43025-0200",
        "mfr": "Molex",
        "notes": "2-pos 2x1 3.00mm R/A metal-clip gold Micro-Fit 3.0 logic +12V/GND header (8.5A/pin)",
    },
    "OUT_CH1_10_RTMR": {
        "mpn": "43045-1022 + 172952-1001 + 2x 172953-1001 TPA",
        "mfr": "Molex",
        "notes": "10-pos 2x5 3.00mm R/A metal-clip gold Micro-Fit 3.0 unified outputs OUT 1-5 (row B) + OUT 6-10 (row T)",
    },
    "INPUTS_KAC001_IGN": {
        "mpn": "43045-1222 + 172952-1201 + 2x 172953-1201 TPA",
        "mfr": "Molex",
        "notes": "12-pos 2x6 3.00mm R/A metal-clip gold Micro-Fit 3.0 IN1-8 + IGN + 3x GND",
    },
    "CAN_IHS_BUS": {
        "mpn": "43045-0422 + 172952-0401 + 2x 172953-0401 TPA",
        "mfr": "Molex",
        "notes": "4-pos 2x2 3.00mm R/A metal-clip gold Micro-Fit 3.0 Jeep JK CAN-IHS bus tap (H/L/2xG)",
    },
    "ADDR_RGB_DATA": {
        "mpn": "43045-0622 + 172952-0601 + 2x 172953-0601 TPA",
        "mfr": "Molex",
        "notes": "6-pos 2x3 3.00mm R/A metal-clip gold Micro-Fit 3.0 dual 5V addressable RGB data (D1/G/D2/3xG)",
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
        if "APA1606" in fp_short:
            if val.endswith(("_GREEN", "_GRN")):
                color = "SIDE_GREEN"
            elif val.endswith(("_AMB", "_YEL")):
                color = "SIDE_AMBER"
            else:
                raise KeyError(f"Unknown side-LED color value: {ref}={val}")
        elif val.endswith(("_GREEN", "_GRN")):
            color = "GREEN"
        elif val.endswith("_RED"):
            color = "RED"
        elif val.endswith(("_AMB", "_YEL")):
            color = "AMBER"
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
