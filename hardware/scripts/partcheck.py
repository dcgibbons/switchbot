#!/usr/bin/env python3
"""Check every SwitchBot SMT part against JLCPCB's live LCSC SMT catalog API.

Modeled on c128-memory's partcheck.py:
- Supports `--search <keyword>` to inspect live LCSC part codes, library tiers (base/expand),
  packages, and stock counts.
- Default mode verifies every populated SMT component in `parts_catalog.py`, failing on
  missing/mismatched C-numbers or catalog unreachability (unless `--offline` is passed).
"""

from __future__ import annotations
import argparse
import json
import re
import sys
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

URL = "https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/selectSmtComponentList"
LOW_STOCK = 50


def search_catalog(keyword: str, page_size: int = 25) -> List[Dict[str, Any]]:
    req = urllib.request.Request(
        URL,
        data=json.dumps({"keyword": keyword, "currentPage": 1, "pageSize": page_size}).encode(),
        headers={"Content-Type": "application/json", "User-Agent": "SwitchBot-PartCheck/1.0"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        payload = json.load(resp)
    return payload.get("data", {}).get("componentPageInfo", {}).get("list") or []


def _value_tokens(value: str) -> List[str]:
    v = value.strip()
    if re.fullmatch(r"[\d.]+[kKM]?", v):
        return [v + "Ω", v]
    return [v]


def verify_parts(entries: List[Dict[str, Any]], offline: bool = False) -> Tuple[bool, List[str]]:
    if offline:
        return True, ["part check: skipped (--offline)"]

    lines: List[str] = []
    ok = True
    cache: Dict[str, Optional[Dict[str, Any]]] = {}

    for entry in entries:
        lcsc = (entry.get("lcsc") or "").strip()
        assembly = entry.get("assembly", "")
        refs = ",".join(entry.get("refs", []))
        mpn = (entry.get("mpn") or "").strip()
        val = (entry.get("value") or "").strip()
        pkg_hint = (entry.get("pkg_hint") or "").strip()
        match_tokens = entry.get("match_tokens") or []

        if assembly in ("DNP_HAND", "HAND_GLOBAL", "JLCPCB_GLOBAL_SRC", "MECHANICAL") or not lcsc or lcsc in ("N/A", "GLOBAL_SRC"):
            continue

        if lcsc not in cache:
            try:
                hits = search_catalog(lcsc)
            except Exception as exc:
                lines.insert(0, f"part check: INCOMPLETE (catalog unreachable at {refs} {lcsc}: {exc}); pass --offline to skip")
                return False, lines
            cache[lcsc] = next((h for h in hits if h.get("componentCode") == lcsc), None)

        hit = cache[lcsc]
        if not hit:
            ok = False
            lines.append(f"  FAIL {refs:<18s} {lcsc}: LCSC code not found in JLCPCB SMT catalog")
            continue

        model = (hit.get("componentModelEn") or "").strip()
        desc = (hit.get("describe") or "").strip()
        spec = (hit.get("componentSpecificationEn") or "").strip()
        tier = hit.get("componentLibraryType") or "?"
        stock = int(hit.get("stockCount") or 0)

        if match_tokens:
            good = all(t.upper() in (model + " " + desc + " " + spec).upper() for t in match_tokens)
            what = f"tokens {match_tokens} vs '{model}' / '{spec}' / '{desc[:60]}'"
        elif mpn:
            good = model.upper().startswith(mpn.upper()) or mpn.upper() in model.upper()
            what = f"model '{model}' vs MPN '{mpn}'"
        else:
            good = any(t.upper() in (desc + " " + model).upper() for t in _value_tokens(val))
            what = f"'{desc[:50]}' vs value '{val}'"

        if pkg_hint and pkg_hint.upper() not in (spec + " " + desc).upper():
            good = False
            what += f" (package '{spec}' missing '{pkg_hint}')"

        if assembly == "JLCPCB_BASIC" and tier != "base":
            ok = False
            lines.append(f"  FAIL {refs:<18s} {lcsc}: marked JLCPCB_BASIC in catalog but JLCPCB reports '{tier}'")
            continue

        if not good:
            ok = False
            lines.append(f"  FAIL {refs:<18s} {lcsc}: mismatch ({what})")
            continue

        if stock < LOW_STOCK:
            lines.append(f"  warn {refs:<18s} {lcsc} {model} [{tier}, {spec}]: low stock {stock}")
        else:
            lines.append(f"  ok   {refs:<18s} {lcsc} {model} [{tier}, {spec}, stock={stock}]")

    lines.insert(0, f"part check: {'ALL VERIFIED' if ok else 'PROBLEMS FOUND'}")
    return ok, lines


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--search", help="Search JLCPCB live SMT catalog by keyword/MPN/C-number")
    ap.add_argument("--limit", type=int, default=15, help="Max results for --search")
    ap.add_argument("--offline", action="store_true", help="Skip live network check")
    args = ap.parse_args()

    if args.search:
        hits = search_catalog(args.search, page_size=max(args.limit, 25))
        if not hits:
            print(f"No hits for '{args.search}'")
            return
        for h in hits[: args.limit]:
            print(
                f"{h.get('componentCode','?'):10s} "
                f"{h.get('componentLibraryType','?'):6s} "
                f"stock={int(h.get('stockCount') or 0):8d} "
                f"pkg={str(h.get('componentSpecificationEn') or '?'):18s} "
                f"model={str(h.get('componentModelEn') or '?'):30s} "
                f"| {(h.get('describe') or '')[:80]}"
            )
        return

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import parts_catalog

    ok, lines = verify_parts(parts_catalog.get_catalog_groups(), offline=args.offline)
    print("\n".join(lines))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
