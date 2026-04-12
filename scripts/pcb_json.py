from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from simp_sexp import Sexp

from pykicad.parser.kicad_sexp import read_sexp_from_file


CONTAINER_LIST_KEYS = {"layers"}
REPEATED_SAME_NAME_KEYS = {"xy"}
BARE_STRING_RE = re.compile(r"^[A-Za-z0-9_.*:+/\-]+$")
NUMERIC_STRING_RE = re.compile(r"^[+-]?(?:\d+(?:\.\d+)?|\.\d+)$")


def _singular(word: str) -> str:
    if word in REPEATED_SAME_NAME_KEYS:
        return word
    if word.endswith("ies") and len(word) > 3:
        return word[:-3] + "y"
    if word.endswith("s") and len(word) > 1:
        return word[:-1]
    return word


def _atom(value: Any) -> Any:
    if isinstance(value, bool):
        return "yes" if value else "no"
    if value is None:
        return '""'
    if isinstance(value, (int, float)):
        return value
    if not isinstance(value, str):
        return str(value)
    if value.startswith('"') and value.endswith('"'):
        return value
    if value == "" or NUMERIC_STRING_RE.match(value) or not BARE_STRING_RE.match(value):
        escaped = value.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    return value


def _is_scalar_list(value: list[Any]) -> bool:
    return all(not isinstance(item, (dict, list)) for item in value)


def _is_numeric_array_list(value: list[Any]) -> bool:
    return all(
        isinstance(item, list)
        and item
        and all(not isinstance(child, (dict, list)) for child in item)
        for item in value
    )


def _serialize_repeated_items(name: str, value: list[Any]) -> list[Sexp]:
    singular = _singular(name)
    items: list[Sexp] = []
    for item in value:
        items.append(_serialize_named(singular, item))
    return items


def _serialize_named(name: str, value: Any) -> Sexp:
    if isinstance(value, dict):
        expr: list[Any] = [name]
        non_required_items = [
            (key, item) for key, item in value.items() if key not in {"_required", "_requireds"}
        ]
        if "_required" not in value and "_requireds" not in value and len(non_required_items) == 1:
            wrapper_key, wrapper_value = non_required_items[0]
            if isinstance(wrapper_value, dict):
                expr.append(_atom(wrapper_key))
                if "_requireds" in wrapper_value:
                    expr.extend(_atom(item) for item in wrapper_value["_requireds"])
                elif "_required" in wrapper_value:
                    expr.append(_atom(wrapper_value["_required"]))
                for child_key, child_item in wrapper_value.items():
                    if child_key in {"_required", "_requireds"}:
                        continue
                    expr.extend(_serialize_field(child_key, child_item))
                return Sexp(expr)

        if "_requireds" in value:
            expr.extend(_atom(item) for item in value["_requireds"])
        elif "_required" in value:
            expr.append(_atom(value["_required"]))

        for key, item in non_required_items:
            expr.extend(_serialize_field(key, item))
        return Sexp(expr)

    if isinstance(value, list):
        if _is_scalar_list(value):
            return Sexp([name, *(_atom(item) for item in value)])
        if name in REPEATED_SAME_NAME_KEYS:
            return Sexp([name, *(_atom(item) for item in value)])
        if name in CONTAINER_LIST_KEYS and _is_numeric_array_list(value):
            return Sexp([name, *[Sexp([_atom(item) for item in row]) for row in value]])

        expr: list[Any] = [name]
        for item in value:
            if isinstance(item, list):
                expr.append(Sexp([_atom(child) for child in item]))
            elif isinstance(item, dict):
                for child in _serialize_field(_singular(name), item):
                    expr.append(child)
            else:
                expr.append(_atom(item))
        return Sexp(expr)

    return Sexp([name, _atom(value)])


def _serialize_field(name: str, value: Any) -> list[Sexp]:
    if isinstance(value, list):
        if not value:
            return [Sexp([name])]
        if _is_scalar_list(value):
            return [_serialize_named(name, value)]
        if name in REPEATED_SAME_NAME_KEYS:
            return _serialize_repeated_items(name, value)
        if name in CONTAINER_LIST_KEYS and _is_numeric_array_list(value):
            return [_serialize_named(name, value)]
        return _serialize_repeated_items(name, value)
    return [_serialize_named(name, value)]


def parsed_board_to_sexp(parsed: dict[str, Any]) -> Sexp:
    if "kicad_pcb" not in parsed or not isinstance(parsed["kicad_pcb"], dict):
        raise ValueError("JSON must contain a top-level 'kicad_pcb' object.")
    return _serialize_named("kicad_pcb", parsed["kicad_pcb"])


def pcb_to_json_file(
    board_path: str | Path,
    *,
    output: str | Path | None = None,
    indent: int = 2,
) -> Path:
    source = Path(board_path)
    target = Path(output) if output is not None else source.with_suffix(".json")
    parsed = read_sexp_from_file(str(source))
    target.write_text(json.dumps(parsed, indent=indent, sort_keys=True) + "\n", encoding="utf-8")
    return target


def json_to_pcb_file(
    json_path: str | Path,
    *,
    output: str | Path | None = None,
) -> Path:
    source = Path(json_path)
    target = Path(output) if output is not None else source.with_suffix(".kicad_pcb")
    parsed = json.loads(source.read_text(encoding="utf-8"))
    sexp = parsed_board_to_sexp(parsed)
    target.write_text(sexp.to_str() + "\n", encoding="utf-8")
    return target
