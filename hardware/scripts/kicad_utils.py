#!/usr/bin/env python3
"""S-expression parser, KiCad 9 symbol loader (with extends resolution), and schematic helpers."""

from __future__ import annotations
import copy
import os
import re
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

KICAD_SYM_DIR = Path("/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols")
NAMESPACE_SB = uuid.UUID("7f3b8c10-5c4a-4b2e-9a1d-202612090001")


def det_uuid(key: str) -> str:
    return str(uuid.uuid5(NAMESPACE_SB, key))


def tokenize_sexpr(text: str) -> List[str]:
    tokens: List[str] = []
    i = 0
    n = len(text)
    while i < n:
        c = text[i]
        if c in " \t\r\n":
            i += 1
        elif c in "()":
            tokens.append(c)
            i += 1
        elif c == '"':
            j = i + 1
            buf = ['"']
            while j < n:
                ch = text[j]
                if ch == "\\" and j + 1 < n:
                    buf.append(ch)
                    buf.append(text[j + 1])
                    j += 2
                elif ch == '"':
                    buf.append('"')
                    j += 1
                    break
                else:
                    buf.append(ch)
                    j += 1
            tokens.append("".join(buf))
            i = j
        else:
            j = i
            while j < n and text[j] not in ' \t\r\n()':
                j += 1
            tokens.append(text[i:j])
            i = j
    return tokens


def parse_sexpr(text: str) -> Any:
    tokens = tokenize_sexpr(text)
    stack: List[List[Any]] = [[]]
    for tok in tokens:
        if tok == "(":
            lst: List[Any] = []
            stack[-1].append(lst)
            stack.append(lst)
        elif tok == ")":
            if len(stack) == 1:
                raise ValueError("Unmatched ')' in s-expression")
            stack.pop()
        else:
            stack[-1].append(tok)
    if len(stack) != 1:
        raise ValueError("Unclosed '(' in s-expression")
    return stack[0][0] if len(stack[0]) == 1 else stack[0]


def unquote(s: str) -> str:
    if isinstance(s, str) and len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        return bytes(s[1:-1], "utf-8").decode("unicode_escape") if "\\" in s[1:-1] else s[1:-1]
    return str(s)


def quote(s: str) -> str:
    escaped = s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{escaped}"'


def format_sexpr(node: Any, indent: int = 0) -> str:
    if not isinstance(node, list):
        return str(node)
    if not node:
        return "()"
    head = node[0]
    # Keep short leaf lists on one line
    has_sublist = any(isinstance(x, list) for x in node)
    if not has_sublist and len(node) <= 8:
        return "(" + " ".join(format_sexpr(x) for x in node) + ")"
    # Compact single-line formatting for tiny coordinate/font/stroke clauses
    compact_heads = {
        "at", "xy", "pts", "size", "stroke", "fill", "font", "effects",
        "offset", "start", "end", "mid", "center", "radius", "length",
        "pin_names", "pin_numbers", "hide", "exclude_from_sim", "in_bom",
        "on_board", "embedded_fonts", "justify", "color",
    }
    if head in compact_heads and all(
        not isinstance(x, list) or (len(x) <= 4 and not any(isinstance(y, list) for y in x))
        for x in node
    ):
        flat = "(" + " ".join(format_sexpr(x) for x in node) + ")"
        if len(flat) < 100:
            return flat
    pad = "\t" * indent
    inner_pad = "\t" * (indent + 1)
    parts = [f"({format_sexpr(head)}"]
    for item in node[1:]:
        if isinstance(item, list):
            parts.append(f"\n{inner_pad}{format_sexpr(item, indent + 1)}")
        else:
            parts.append(f" {item}")
    if any(isinstance(x, list) for x in node[1:]):
        parts.append(f"\n{pad})")
    else:
        parts.append(")")
    return "".join(parts)


class SymbolLibraryCache:
    def __init__(self, custom_lib_path: Optional[Path] = None):
        self.libs: Dict[str, Dict[str, List[Any]]] = {}
        self.custom_lib_path = custom_lib_path

    def _load_lib_file(self, lib_name: str, path: Path) -> Dict[str, List[Any]]:
        tree = parse_sexpr(path.read_text(encoding="utf-8"))
        syms: Dict[str, List[Any]] = {}
        for item in tree[1:]:
            if isinstance(item, list) and item and item[0] == "symbol":
                name = unquote(item[1])
                syms[name] = item
        self.libs[lib_name] = syms
        return syms

    def get_lib(self, lib_name: str) -> Dict[str, List[Any]]:
        if lib_name in self.libs:
            return self.libs[lib_name]
        if lib_name == "switchbot" and self.custom_lib_path and self.custom_lib_path.exists():
            return self._load_lib_file(lib_name, self.custom_lib_path)
        path = KICAD_SYM_DIR / f"{lib_name}.kicad_sym"
        if not path.exists():
            raise FileNotFoundError(f"Symbol library not found: {path}")
        return self._load_lib_file(lib_name, path)

    def get_flattened_symbol(self, lib_name: str, sym_name: str, full_id: Optional[str] = None) -> List[Any]:
        syms = self.get_lib(lib_name)
        if sym_name not in syms:
            raise KeyError(f"Symbol {sym_name} not found in {lib_name}")
        sym = copy.deepcopy(syms[sym_name])

        # Resolve (extends "...") recursively
        extends_node = next((x for x in sym[2:] if isinstance(x, list) and x[0] == "extends"), None)
        if extends_node is not None:
            parent_name = unquote(extends_node[1])
            parent = self.get_flattened_symbol(lib_name, parent_name, full_id=None)
            # Merge properties from child over parent, keeping parent sub-symbols (renamed!)
            child_props: Dict[str, List[Any]] = {}
            child_attrs: Dict[str, List[Any]] = {}
            child_units: List[List[Any]] = []
            for item in sym[2:]:
                if not isinstance(item, list):
                    continue
                if item[0] == "extends":
                    continue
                elif item[0] == "property":
                    child_props[unquote(item[1])] = item
                elif item[0] == "symbol":
                    child_units.append(item)
                else:
                    child_attrs[item[0]] = item

            merged: List[Any] = ["symbol", sym[1]]
            seen_props = set()
            seen_attrs = set()
            for item in parent[2:]:
                if not isinstance(item, list):
                    continue
                if item[0] == "property":
                    pname = unquote(item[1])
                    seen_props.add(pname)
                    merged.append(child_props.get(pname, item))
                elif item[0] == "symbol":
                    sub = copy.deepcopy(item)
                    sub_name = unquote(sub[1])
                    # Replace parent prefix with child name
                    if sub_name.startswith(parent_name + "_"):
                        sub[1] = quote(sym_name + sub_name[len(parent_name):])
                    merged.append(sub)
                else:
                    seen_attrs.add(item[0])
                    merged.append(child_attrs.get(item[0], item))

            for pname, pnode in child_props.items():
                if pname not in seen_props:
                    merged.append(pnode)
            for aname, anode in child_attrs.items():
                if aname not in seen_attrs:
                    merged.append(anode)
            merged.extend(child_units)
            sym = merged

        if full_id is not None:
            sym[1] = quote(full_id)
        return sym


def get_symbol_pins(sym_node: List[Any]) -> Dict[str, Dict[str, Any]]:
    """Return dict keyed by pin number -> {x, y, rot, name, etype}."""
    pins: Dict[str, Dict[str, Any]] = {}
    for item in sym_node[2:]:
        if isinstance(item, list) and item and item[0] == "symbol":
            for sub in item[2:]:
                if isinstance(sub, list) and sub and sub[0] == "pin":
                    etype = str(sub[1])
                    at_node = next(x for x in sub[2:] if isinstance(x, list) and x[0] == "at")
                    name_node = next(x for x in sub[2:] if isinstance(x, list) and x[0] == "name")
                    num_node = next(x for x in sub[2:] if isinstance(x, list) and x[0] == "number")
                    px = float(at_node[1])
                    py = float(at_node[2])
                    prot = float(at_node[3]) if len(at_node) > 3 else 0.0
                    pnum = unquote(num_node[1])
                    pname = unquote(name_node[1])
                    pins[pnum] = {
                        "number": pnum,
                        "name": pname,
                        "etype": etype,
                        "x": px,
                        "y": py,
                        "rot": prot,
                    }
    return pins


def pin_sheet_pos(sx: float, sy: float, rot: int, px: float, py: float) -> Tuple[float, float]:
    """Convert symbol-local (+Y up) pin coordinates to schematic sheet (+Y down) coordinates."""
    r = rot % 360
    if r == 0:
        return round(sx + px, 2), round(sy - py, 2)
    elif r == 90:
        return round(sx - py, 2), round(sy - px, 2)
    elif r == 180:
        return round(sx - px, 2), round(sy + py, 2)
    elif r == 270:
        return round(sx + py, 2), round(sy + px, 2)
    raise ValueError(f"Unsupported rotation: {rot}")


def set_sym_property(sym_node: List[Any], prop_name: str, value: str, hide: Optional[bool] = None) -> None:
    for item in sym_node[2:]:
        if isinstance(item, list) and item and item[0] == "property" and unquote(item[1]) == prop_name:
            item[2] = quote(value)
            if hide is not None:
                eff = next((x for x in item[3:] if isinstance(x, list) and x[0] == "effects"), None)
                if eff is not None:
                    eff[:] = [x for x in eff if not (isinstance(x, list) and x[0] == "hide")]
                    if hide:
                        eff.append(["hide", "yes"])
            return
    eff = ["effects", ["font", ["size", "1.27", "1.27"]]]
    if hide:
        eff.append(["hide", "yes"])
    sym_node.append(["property", quote(prop_name), quote(value), ["at", "0", "0", "0"], eff])
