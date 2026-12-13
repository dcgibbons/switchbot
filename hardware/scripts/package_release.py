#!/usr/bin/env python3
"""Package verified SwitchBot v1.0 Rev C fabrication outputs and docs into dist/switchbot-<version>.zip.

Refuses to package if fab/ is missing, ERC/DRC reports are not clean, or outputs are older than
hardware generator scripts (pass --allow-stale to override freshness).
"""

from __future__ import annotations
import argparse
import re
import subprocess
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
HW_DIR = ROOT / "hardware"
FAB_DIR = HW_DIR / "fab"
DOCS_DIR = HW_DIR / "docs"

REQUIRED_FAB = [
    "switchbot-revC-gerbers.zip",
    "jlc-bom.csv",
    "jlc-cpl.csv",
    "macrofab-bom.csv",
    "macrofab-cpl.csv",
    "switchbot-revC.XYRS",
    "switchbot-revC-schematic.pdf",
    "switchbot-revC-fit-check-1to1.pdf",
    "mouser-1board.csv",
    "mouser-2boards.csv",
    "erc.rpt",
    "drc.rpt",
]

REQUIRED_DOCS = [
    "pcb_top.png",
    "pcb_bottom.png",
]

SOURCE_FILES = [
    "hardware/switchbot.kicad_pcb",
    "hardware/switchbot.kicad_sch",
    "hardware/scripts/clean_silkscreen.py",
    "hardware/scripts/partcheck.py",
    "hardware/scripts/parts_catalog.py",
    "hardware/scripts/build_symbol_lib.py",
    "hardware/scripts/build_footprint_lib.py",
    "hardware/scripts/sync_pcb_footprints.py",
    "hardware/scripts/build_fab.py",
]


def fail(msg: str) -> None:
    sys.exit(f"package_release: {msg}")


def check_reports() -> None:
    erc = (FAB_DIR / "erc.rpt").read_text(encoding="utf-8")
    drc = (FAB_DIR / "drc.rpt").read_text(encoding="utf-8")

    # Strip harmless sandbox lib_symbol_issues/lib_footprint_issues warnings only if checking error counts
    if "** Found 0 unconnected pads" not in drc and "Found 0 unconnected items" not in drc:
        # Check kicad 9 wording in drc.rpt
        m_unc = re.search(r"\*\* Found (\d+) unconnected", drc)
        if not m_unc or int(m_unc.group(1)) != 0:
            fail("drc.rpt has unconnected items; rebuild with `make fab`")

    # Check zero `; error` in DRC
    drc_errors = drc.count("; error")
    if drc_errors > 0:
        fail(f"drc.rpt reports {drc_errors} DRC error(s); rebuild cleanly")

    # Check ERC has 0 errors
    m_erc = re.search(r"ERC messages:\s*(\d+)\s+Errors\s+(\d+)\s+Warnings\s+(\d+)", erc)
    if m_erc and int(m_erc.group(2)) != 0:
        fail(f"erc.rpt reports {m_erc.group(2)} ERC error(s); rebuild cleanly")
    if not m_erc and "Errors 0" not in erc and "; error" in erc:
        fail("erc.rpt reports errors; rebuild cleanly")


def check_fresh(allow_stale: bool, version: str) -> None:
    if allow_stale:
        return
    z_name = "switchbot-revC-gerbers.zip" if "revC" in version else ("switchbot-revB-gerbers.zip" if "revB" in version else "switchbot-revA-gerbers.zip")
    z_mtime = (FAB_DIR / z_name).stat().st_mtime
    newer = [s for s in SOURCE_FILES if (ROOT / s).exists() and (ROOT / s).stat().st_mtime > z_mtime]
    if newer:
        fail(f"fab/ is older than {', '.join(newer)}; run `make fab` or pass --allow-stale")


def git_rev() -> str:
    try:
        rev = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
        dirty = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain", "--untracked-files=no"], capture_output=True, text=True).stdout.strip()
        return f"{rev}{'-dirty' if dirty else ''}" if rev else "unknown"
    except OSError:
        return "unknown"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--version", default="v1.0-revC")
    ap.add_argument("--out", default="dist")
    ap.add_argument("--allow-stale", action="store_true")
    args = ap.parse_args()

    if not FAB_DIR.is_dir():
        fail("hardware/fab/ missing; run `make fab` first")

    entries = []
    prefix = f"switchbot-{args.version}"
    for f in REQUIRED_FAB:
        p = FAB_DIR / f
        if not p.exists():
            fail(f"missing hardware/fab/{f}; run `make fab`")
        entries.append((p, f"{prefix}/fab/{f}"))
    for f in REQUIRED_DOCS:
        p = DOCS_DIR / f
        if not p.exists():
            fail(f"missing hardware/docs/{f}; run `make fab`")
        entries.append((p, f"{prefix}/docs/{f}"))
    for rel in ("README.md", "docs/SPECIFICATION.md", "docs/BOM.csv"):
        p = ROOT / rel
        if p.exists():
            entries.append((p, f"{prefix}/{rel}"))

    check_reports()
    check_fresh(args.allow_stale, args.version)

    out_dir = ROOT / args.out
    out_dir.mkdir(parents=True, exist_ok=True)
    zpath = out_dir / f"switchbot-{args.version}.zip"
    info = (
        f"SwitchBot {args.version}\n"
        f"source commit: {git_rev()}\n"
        f"packaged: {time.strftime('%Y-%m-%d', time.gmtime())}\n"
        f"pcb: 126x72mm 4-layer FR-4 1oz outer / 0.5oz inner copper (JLC04161H-7628, Economic PCBA, custom 3D-printed ASA case)\n"
    )
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(f"{prefix}/BUILD-INFO.txt", info)
        for src, arc in entries:
            z.write(src, arc)

    print(f"wrote {zpath.relative_to(ROOT)} ({len(entries) + 1} files, {zpath.stat().st_size / 1024:.0f} KB)")
    print(info, end="")


if __name__ == "__main__":
    main()
