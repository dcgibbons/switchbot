#!/usr/bin/env python3
"""Canonical live-verified BOM, LCSC part numbers, and assembly metadata for SwitchBot v1.0 Rev A."""

from __future__ import annotations
import re
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Tuple

HW_DIR = Path(__file__).resolve().parent.parent
PCB_PATH = HW_DIR / "switchbot.kicad_pcb"

# Maps schematic/PCB Value -> {comment, lcsc, mpn, mfr, assembly, pkg_hint, match_tokens, notes}
# `assembly` values:
#   JLCPCB_BASIC    -> Placed by JLCPCB SMT (zero extended setup fee)
#   JLCPCB_EXTENDED -> Placed by JLCPCB SMT (extended feeder)
#   HAND_GLOBAL     -> Hand-solder or JLCPCB Global Sourcing (excluded from standard JLC SMD BOM/CPL)
#   DNP_HAND        -> THT mechanical/terminal fitted manually (excluded from JLC SMD BOM/CPL)
VALUE_CATALOG: Dict[str, Dict[str, Any]] = {
    # --- ICs & Active Semiconductors ---
    "ESP32-S3-WROOM-1-N16R8": {
        "comment": "ESP32-S3-WROOM-1-N16R8",
        "lcsc": "C2913202",
        "mpn": "ESP32-S3-WROOM-1-N16R8",
        "mfr": "Espressif Systems",
        "assembly": "HAND_GLOBAL",
        "pkg_hint": "25.5x18",
        "notes": "Hand-solder (unlocks JLCPCB Economic PCBA; drop-in N8 C2913198 / N16 C2913199 / N16R2 C2913205 / N16R8 C2913202)",
    },
    "LMR36520ADDAR": {
        "comment": "LMR36520ADDAR",
        "lcsc": "C2879422",
        "mpn": "LMR36520ADDAR",
        "mfr": "Texas Instruments",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "SOPowerPAD-8",
        "notes": "U2 (3V3_SYS always-on buck) & U3 (5V_AUX LED buck)",
    },
    "TPS7B8150QDRVRQ1": {
        "comment": "TPS7B8150QDRVRQ1",
        "lcsc": "C2876221",
        "mpn": "TPS7B8150QDRVRQ1",
        "mfr": "Texas Instruments",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "WSON-6",
        "notes": "Always-on 5V_CAN LDO (~3uA Iq for CAN WUP)",
    },
    "AP2112K-3.3": {
        "comment": "AP2112K-3.3TRG1",
        "lcsc": "C51118",
        "mpn": "AP2112K-3.3TRG1",
        "mfr": "Diodes Incorporated",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "SOT-25-5",
        "notes": "USB-C bench 3.3V regulator (OR-ed via SS14)",
    },
    "BTS7004-1EPP": {
        "comment": "BTS7004-1EPP",
        "lcsc": "C534825",
        "mpn": "BTS7004-1EPP",
        "mfr": "Infineon Technologies",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "TSDSO-14",
        "notes": "CH1-CH6 15A smart high-side PROFET+2",
    },
    "BTS50015-1TAD": {
        "comment": "BTS50015-1TAD",
        "lcsc": "GLOBAL_SRC",
        "mpn": "BTS500151TADXUMA1",
        "mfr": "Infineon Technologies",
        "assembly": "HAND_GLOBAL",
        "pkg_hint": "TO-263-7",
        "notes": "CH7-CH8 33A Power PROFET (hand-solder BTS50015-1TAD or drop-in 25A BTS50025-1TAD from DigiKey/Mouser)",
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
        "notes": "U15 (8-ch input ADC mux) & U16 (8-ch IS sense mux)",
    },
    "TCA9555PWR": {
        "comment": "TCA9555PWR",
        "lcsc": "C465732",
        "mpn": "TCA9555PWR",
        "mfr": "Texas Instruments",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "TSSOP-24",
        "notes": "I2C expanders 0x20 (LEDs) & 0x21 (enables + sys LEDs)",
    },
    "LM66200DRLR": {
        "comment": "LM66200DRLR",
        "lcsc": "C3235556",
        "mpn": "LM66200DRLR",
        "mfr": "Texas Instruments",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "SOT-583-8",
        "notes": "2.5A 5.5V dual ideal-diode +3V3 mux (zero reverse leakage/droop)",
    },
    "LM393": {
        "comment": "LM393",
        "lcsc": "C2829427",
        "mpn": "LM393",
        "mfr": "Jiangsu Changjing (CJT)",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "SOIC-8",
        "notes": "Dual comparator (Ch A INPUT_WAKE_N @ 0.77V ref; Ch B tied off)",
    },
    "SN74AHCT1G125DBVR": {
        "comment": "SN74AHCT1G125DBVR",
        "lcsc": "C7484",
        "mpn": "SN74AHCT1G125DBVR",
        "mfr": "Texas Instruments",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "SOT-23-5",
        "notes": "5V buffers: U19-U20 ADDR_LED1/2 + U21-U24 RGBW gate drivers",
    },
    "AO4406A": {
        "comment": "AO4406A",
        "lcsc": "C2944312",
        "mpn": "AO4406A",
        "mfr": "UMW",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "SOP-8",
        "notes": "30V N-CH MOSFET (5V gate-driven via U21-U24 for 12V RGBW PWM)",
    },
    "AO3400A": {
        "comment": "AO3400A",
        "lcsc": "C20917",
        "mpn": "AO3400A",
        "mfr": "Alpha & Omega",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "SOT-23",
        "notes": "30V 5.7A N-CH MOSFET (Vgs(th)<=1.45V; Q5 LED_OE_N + Q6 INPUT_WAKE)",
    },
    "AO3401A": {
        "comment": "AO3401A",
        "lcsc": "C15127",
        "mpn": "AO3401A",
        "mfr": "Alpha & Omega",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "SOT-23",
        "notes": "-30V -4A P-CH MOSFET (zero-droop USB 3V3 power-path switch Q7)",
    },
    "BSS138": {
        "comment": "2N7002",
        "lcsc": "C8545",
        "mpn": "2N7002",
        "mfr": "CJ",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "SOT-23",
        "notes": "LED_OE_N level-shifter gate inverter (Basic pin-compatible drop-in for BSS138)",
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
    "SMBJ24CA": {
        "comment": "SMBJ24CA",
        "lcsc": "C78416",
        "mpn": "SMBJ24CA",
        "mfr": "Brightking / Littelfuse",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "SMB",
        "notes": "600W 24V bidirectional logic-rail TVS",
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
    "SMF6.0A": {
        "comment": "SMF6.0A",
        "lcsc": "C914434",
        "mpn": "SMF6.0A-TP",
        "mfr": "MCC",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "SOD-123FL",
        "notes": "6.0V Vrwm unidirectional ESD diode on addressable RGB data outputs",
    },
    "1N4148WS": {
        "comment": "1N4148WS",
        "lcsc": "C2128",
        "mpn": "1N4148WS",
        "mfr": "Jiangsu Changjing (CJT)",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "SOD-323",
        "notes": "Anti-parallel reverse clamp protecting OUT1-8_ON LEDs from -29V inductive kickback",
    },
    "SMF5.0A": {
        "comment": "SMF5.0A",
        "lcsc": "C193402",
        "mpn": "SMF5.0A",
        "mfr": "Jingdao / Littelfuse",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "SOD-123FL",
        "notes": "5V ESD diode on addressable RGB data outputs",
    },
    "USBLC6-2SC6": {
        "comment": "USBLC6-2SC6",
        "lcsc": "C2827654",
        "mpn": "USBLC6-2SC6",
        "mfr": "Tech Public / ST",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "SOT-23-6",
        "notes": "USB 2.0 ESD protection array",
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
    "BAT54S": {
        "comment": "BAT54S",
        "lcsc": "C7420333",
        "mpn": "BAT54S",
        "mfr": "R+O / Nexperia",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "SOT-23",
        "notes": "Dual series Schottky clamp diodes to 3V3/GND",
    },
    "BAT54A": {
        "comment": "BAT54A",
        "lcsc": "C181199",
        "mpn": "BAT54A",
        "mfr": "Hottech / Nexperia",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "SOT-23",
        "notes": "Dual common-anode Schottky for diode-OR wake",
    },
    "SS36": {
        "comment": "SS36C",
        "lcsc": "C16237",
        "mpn": "SS36C",
        "mfr": "MDD",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "SMC",
        "notes": "60V 3A SMC Schottky (D31 logic rev-pol, D32-D35 RGBW flyback, D38 PROFET_GND rev-pol)",
    },
    "SS14": {
        "comment": "SS14",
        "lcsc": "C2480",
        "mpn": "SS14",
        "mfr": "MDD / Shikues",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "SMA",
        "notes": "40V 1A SMA Schottky (D36 3V3_BUCK OR-ing + D38 PROFET_GND rev-pol)",
    },
    "BAS21": {
        "comment": "BAS21,215",
        "lcsc": "C8661",
        "mpn": "BAS21,215",
        "mfr": "Nexperia",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "SOT-23",
        "notes": "PROFET ground reverse-polarity diode (superseded by D38 SS14)",
    },
    # --- Fuses, Inductors, Choke, NTC, Switches ---
    "1.1A_PTC": {
        "comment": "1812L110/33MR",
        "lcsc": "C142747",
        "mpn": "1812L110/33MR",
        "mfr": "Littelfuse",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "1812",
        "notes": "Logic rail 1.1A 33V resettable PTC fuse",
    },
    "1.0A_PTC": {
        "comment": "1206L100/16NR",
        "lcsc": "C7542956",
        "mpn": "1206L100/16NR",
        "mfr": "LUTE",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "1206",
        "notes": "5V_AUX addressable LED 1.0A 16V PTC fuse",
    },
    "10uH_3.5A": {
        "comment": "SRP6060FA-100M",
        "lcsc": "C2046759",
        "mpn": "SRP6060FA-100M",
        "mfr": "Bourns",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "6.6x6.4",
        "notes": "10uH 5A shielded power inductor for U2/U3 LMR36520 bucks",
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
        "notes": "10k 3950K 0805 NTC thermistor near CH7/CH8",
    },
    "BOOT": {
        "comment": "B3FS-1000P",
        "lcsc": "C271750",
        "mpn": "B3FS-1000P",
        "mfr": "Omron",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "6.3x6",
        "notes": "ESP32-S3 manual BOOT button",
    },
    "RESET": {
        "comment": "B3FS-1000P",
        "lcsc": "C271750",
        "mpn": "B3FS-1000P",
        "mfr": "Omron",
        "assembly": "JLCPCB_EXTENDED",
        "pkg_hint": "6.3x6",
        "notes": "ESP32-S3 manual RESET button",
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
        "notes": "0603 X7R 50V decoupling",
    },
    "100nF_25V": {
        "comment": "100nF 50V",
        "lcsc": "C14663",
        "mpn": "CC0603KRX7R9BB104",
        "mfr": "Yageo",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["100nF", "50V", "X7R"],
        "notes": "0603 X7R 50V (consolidated w/ 100nF_50V)",
    },
    "100nF_16V": {
        "comment": "100nF 50V",
        "lcsc": "C14663",
        "mpn": "CC0603KRX7R9BB104",
        "mfr": "Yageo",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["100nF", "50V", "X7R"],
        "notes": "0603 X7R 50V (consolidated)",
    },
    "100nF": {
        "comment": "100nF 50V",
        "lcsc": "C14663",
        "mpn": "CC0603KRX7R9BB104",
        "mfr": "Yageo",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["100nF", "50V", "X7R"],
        "notes": "0603 X7R 50V (consolidated)",
    },
    "1uF_16V": {
        "comment": "1uF 50V",
        "lcsc": "C15849",
        "mpn": "CL10A105KB8NNNC",
        "mfr": "Samsung",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["1uF", "50V"],
        "notes": "0603 50V X5R decoupling",
    },
    "1uF": {
        "comment": "1uF 50V",
        "lcsc": "C15849",
        "mpn": "CL10A105KB8NNNC",
        "mfr": "Samsung",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["1uF", "50V"],
        "notes": "0603 50V (consolidated w/ 1uF_16V)",
    },
    "1uF_50V": {
        "comment": "1uF 50V X7R",
        "lcsc": "C28323",
        "mpn": "CL21B105KBFNNNE",
        "mfr": "Samsung",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0805",
        "match_tokens": ["1uF", "50V", "X7R"],
        "notes": "0805 50V X7R for TPS7B8150 input",
    },
    "2.2uF_16V": {
        "comment": "2.2uF 16V",
        "lcsc": "C23630",
        "mpn": "CL10A225KO8NNNC",
        "mfr": "Samsung",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["2.2uF", "16V"],
        "notes": "TPS7B8150 output stability cap",
    },
    "10uF_16V": {
        "comment": "10uF 25V",
        "lcsc": "C15850",
        "mpn": "CL21A106KAYNNNE",
        "mfr": "Samsung",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0805",
        "match_tokens": ["10uF", "25V"],
        "notes": "ESP32-S3 bulk decoupling (25V 0805)",
    },
    "22uF_16V": {
        "comment": "22uF 25V",
        "lcsc": "C45783",
        "mpn": "CL21A226MAQNNNE",
        "mfr": "Samsung",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0805",
        "match_tokens": ["22uF", "25V"],
        "notes": "Buck output filter caps (25V 0805)",
    },
    "10nF": {
        "comment": "10nF 50V",
        "lcsc": "C57112",
        "mpn": "0603B103K500NT",
        "mfr": "FH",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["10nF", "50V", "X7R"],
        "notes": "ADC RC filter caps (IN1-8 + IS1-8)",
    },
    "4.7nF": {
        "comment": "4.7nF 50V",
        "lcsc": "C53987",
        "mpn": "0603B472K500NT",
        "mfr": "FH",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["4.7nF", "50V", "X7R"],
        "notes": "CAN split-termination common-mode cap",
    },
    # --- Resistors (All 18/19 JLCPCB Basic) ---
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
    "43k_1%": {
        "comment": "43k 1%",
        "lcsc": "C23172",
        "mpn": "0603WAF4302T5E",
        "mfr": "UNI-ROYAL",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["43kΩ", "±1%"],
        "notes": "3V3_BUCK FB divider (100k/43k -> 3.326V nom into LM66200, Basic)",
    },
    "39k_1%": {
        "comment": "39k 1%",
        "lcsc": "C23153",
        "mpn": "0603WAF3902T5E",
        "mfr": "UNI-ROYAL",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["39kΩ", "±1%"],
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
        "lcsc": "C22894",
        "mpn": "0603WAF2402T5E",
        "mfr": "UNI-ROYAL",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["24kΩ", "±1%"],
        "notes": "5V_AUX buck FB divider (100k/24k -> 5.17V nominal, Basic)",
    },
    "24.9k_1%": {
        "comment": "24k 1%",
        "lcsc": "C22894",
        "mpn": "0603WAF2402T5E",
        "mfr": "UNI-ROYAL",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["24kΩ", "±1%"],
        "notes": "5V_AUX buck FB divider (100k/24k -> 5.17V nominal, Basic)",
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
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["62Ω", "±1%"],
        "notes": "CAN split termination (2x 62R = 124R, ISO 11898 108-132R, Basic)",
    },
    "60_1%": {
        "comment": "62R 1%",
        "lcsc": "C23222",
        "mpn": "0603WAF620JT5E",
        "mfr": "UNI-ROYAL",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0603",
        "match_tokens": ["62Ω", "±1%"],
        "notes": "CAN split termination (2x 62R = 124R, ISO 11898 108-132R, Basic)",
    },
    "10k_0805": {
        "comment": "10k 0805 1%",
        "lcsc": "C17414",
        "mpn": "0805W8F1002T5E",
        "mfr": "UNI-ROYAL",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0805",
        "match_tokens": ["10kΩ", "±1%"],
        "notes": "0805 12V LED dropper resistors (OUT1-8 ON LEDs)",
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
    # --- THT / Mechanical Connectors (Hand Soldered After SMT) ---
    "USB4085-GF-A": {
        "comment": "USB4085-GF-A",
        "lcsc": "C7095263",
        "mpn": "USB4085-GF-A",
        "mfr": "GCT",
        "assembly": "DNP_HAND",
        "notes": "THT Plugin USB-C receptacle (hand-solder w/ THT connectors)",
    },
    "10A_MINI": {
        "comment": "Keystone 3568 + 10A Mini Blade Fuse",
        "lcsc": "N/A",
        "mpn": "3568 + 0297010.WXNV",
        "mfr": "Keystone / Littelfuse",
        "assembly": "DNP_HAND",
        "notes": "Hand-solder THT blade fuse holder",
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
        "notes": "PWR_GREEN, SYS_CAN_GRN, SYS_HB_GRN, OUT1-8_ON_GRN",
    },
    "RED": {
        "comment": "LED 0805 Red (NCD0805R1)",
        "lcsc": "C84256",
        "mpn": "NCD0805R1",
        "mfr": "NCD",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0805",
        "notes": "FLT_1-8_RED, SYS_FLT_RED",
    },
    "AMBER": {
        "comment": "LED 0805 Amber/Yellow (KT-0805Y)",
        "lcsc": "C2296",
        "mpn": "KT-0805Y",
        "mfr": "KENTO",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0805",
        "notes": "IN_1-8_AMB activity LEDs",
    },
    "BLUE": {
        "comment": "LED 0805 Amber/Yellow (KT-0805Y)",
        "lcsc": "C2296",
        "mpn": "KT-0805Y",
        "mfr": "KENTO",
        "assembly": "JLCPCB_BASIC",
        "pkg_hint": "0805",
        "notes": "SYS_BLE status LED (Basic Amber to save $3 fee; drop-in C2293 Blue optional)",
    },
}

THT_CONNECTOR_CATALOG: Dict[str, Dict[str, str]] = {
    "M6_+12V_BATT": {"mpn": "M6 Brass Bolt + Belleville Washer + Locknut (100A stud)", "mfr": "Generic / Hardware", "notes": "Main +12V_BATT M6 stud (100A ext fuse)"},
    "M6_GND": {"mpn": "M6 Brass Bolt + Belleville Washer + Locknut (100A stud)", "mfr": "Generic / Hardware", "notes": "Main GND M6 stud"},
    "OUT_1_15A": {"mpn": "MKDS-3-2-5.08", "mfr": "Phoenix / Degson", "notes": "2-pos 30A output terminal (CH1)"},
    "OUT_2_15A": {"mpn": "MKDS-3-2-5.08", "mfr": "Phoenix / Degson", "notes": "2-pos 30A output terminal (CH2)"},
    "OUT_3_15A": {"mpn": "MKDS-3-2-5.08", "mfr": "Phoenix / Degson", "notes": "2-pos 30A output terminal (CH3)"},
    "OUT_4_15A": {"mpn": "MKDS-3-2-5.08", "mfr": "Phoenix / Degson", "notes": "2-pos 30A output terminal (CH4)"},
    "OUT_5_15A": {"mpn": "MKDS-3-2-5.08", "mfr": "Phoenix / Degson", "notes": "2-pos 30A output terminal (CH5)"},
    "OUT_6_15A": {"mpn": "MKDS-3-2-5.08", "mfr": "Phoenix / Degson", "notes": "2-pos 30A output terminal (CH6)"},
    "OUT_7_30A": {"mpn": "MKDS 5/ 2-7,62 (1868076)", "mfr": "Phoenix Contact", "notes": "2-pos 32A IEC / 30A UL 7.62mm output terminal (CH7)"},
    "OUT_8_30A": {"mpn": "MKDS 5/ 2-7,62 (1868076)", "mfr": "Phoenix Contact", "notes": "2-pos 32A IEC / 30A UL 7.62mm output terminal (CH8)"},
    "INPUTS_KAC001_IGN": {"mpn": "MKDS-1-10-3.81", "mfr": "Phoenix / Degson", "notes": "10-pos 3.81mm universal input + IGN + GND"},
    "CAN_IHS_BUS": {"mpn": "MKDS-1-3-3.81", "mfr": "Phoenix / Degson", "notes": "3-pos 3.81mm Jeep JK CAN-IHS bus tap"},
    "ADDR_RGB_1": {"mpn": "MKDS-1-3-3.81", "mfr": "Phoenix / Degson", "notes": "3-pos 3.81mm Addressable RGB ch 1"},
    "ADDR_RGB_2": {"mpn": "MKDS-1-3-3.81", "mfr": "Phoenix / Degson", "notes": "3-pos 3.81mm Addressable RGB ch 2"},
    "RGBW_12V_ZONE": {"mpn": "MKDS-1,5-5-5.08", "mfr": "Phoenix / Degson", "notes": "5-pos 5.08mm analog 12V RGBW zone"},
    "CAN_TERM": {"mpn": "HDR-2.54-1x2", "mfr": "Generic", "notes": "2-pin 2.54mm CAN termination jumper (OPEN by default)"},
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
        elif val.endswith("_AMB"):
            color = "AMBER"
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
    assert len(items) == 319, f"Expected 319 components (excl. H1-H4), got {len(items)}"
    return sorted(items, key=lambda x: ref_sort_key(x["ref"]))


def get_catalog_groups(pcb_path: Path = PCB_PATH) -> List[Dict[str, Any]]:
    """Group components by (comment, footprint, lcsc, assembly) for BOM & partcheck."""
    groups: Dict[Tuple[str, str, str, str], Dict[str, Any]] = {}
    for item in iter_board_components(pcb_path):
        key = (item["comment"], item["footprint"], item["lcsc"], item["assembly"])
        if key not in groups:
            g = dict(item)
            g["refs"] = []
            groups[key] = g
        groups[key]["refs"].append(item["ref"])

    result = []
    for g in groups.values():
        g["refs"].sort(key=ref_sort_key)
        result.append(g)
    result.sort(key=lambda g: ref_sort_key(g["refs"][0]))
    return result
