"""KiCad-compatible S-expression formatting for newly rendered content."""

from __future__ import annotations

import math
from typing import Any

from pykicad.parser.sexp import SexpSymbol


_XY_COLUMN_LIMIT = 99
_TOKEN_WRAP_COLUMN = 72


def format_kicad_number(value: float) -> str:
    """Format a floating-point value like KiCad's ``FormatDouble2Str``."""

    if not math.isfinite(value):
        raise ValueError("S-expression floats must be finite.")
    if value == 0.0:
        return "0"
    if abs(value) <= 0.0001:
        rendered = f"{value:.16f}".rstrip("0").rstrip(".")
        return "0" if rendered == "-0" else rendered
    return format(value, ".10g")


def _quote_string(value: str) -> str:
    escaped = (
        value.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\r", "\\r")
    )
    return f'"{escaped}"'


def format_kicad_atom(value: Any, *, first: bool = False) -> str:
    """Render one KiCad S-expression atom without source-spelling carryover."""

    if isinstance(value, SexpSymbol):
        return str(value)
    if isinstance(value, str):
        return str(SexpSymbol(value)) if first else _quote_string(value)
    if isinstance(value, bool):
        raise TypeError("Boolean values must be represented by an SexpSymbol.")
    if isinstance(value, int):
        return str(int(value))
    if isinstance(value, float):
        return format_kicad_number(float(value))
    raise TypeError(f"Unsupported s-expression value {value!r}.")


def _compact_sexp(value: Any, *, first: bool = False) -> str:
    if not isinstance(value, list):
        return format_kicad_atom(value, first=first)
    if not value:
        return "()"
    return (
        "("
        + " ".join(
            _compact_sexp(child, first=index == 0) for index, child in enumerate(value)
        )
        + ")"
    )


def format_kicad_sexp(
    value: list[Any],
    *,
    indent_unit: str = "\t",
    newline: str = "\n",
    base_indent: str = "",
) -> str:
    """Render a list using KiCad 10's normal pretty-printing rules.

    ``base_indent`` is omitted from the first line because callers inserting a
    fragment already own that indentation. It is included on continuation lines
    and in column-limit calculations.
    """

    if not indent_unit or not set(indent_unit) <= {" ", "\t"}:
        raise ValueError("indent_unit must be non-empty horizontal whitespace")
    if newline not in {"\n", "\r\n"}:
        raise ValueError("newline must be '\\n' or '\\r\\n'")
    if not set(base_indent) <= {" ", "\t"}:
        raise ValueError("base_indent must contain only horizontal whitespace")

    source = _compact_sexp(value)
    formatted: list[str] = []
    index = 0
    list_depth = 0
    last_non_whitespace = ""
    in_quote = False
    inserted_space = False
    in_multiline_list = False
    in_xy = False
    column = len(base_indent)
    backslash_count = 0

    def next_non_whitespace(start: int) -> str:
        while start < len(source) and source[start].isspace():
            start += 1
        return source[start] if start < len(source) else ""

    def starts_xy(start: int) -> bool:
        return source.startswith("(xy ", start)

    def append_newline(depth: int, suffix: str = "") -> None:
        nonlocal column
        indentation = base_indent + indent_unit * depth
        formatted.extend((newline, indentation, suffix))
        column = len(indentation) + len(suffix)

    while index < len(source):
        character = source[index]
        following = next_non_whitespace(index)

        if character.isspace() and not in_quote:
            if (
                not inserted_space
                and list_depth > 0
                and last_non_whitespace != "("
                and following not in {")", "("}
            ):
                if in_xy or column < _TOKEN_WRAP_COLUMN:
                    formatted.append(" ")
                    column += 1
                else:
                    append_newline(list_depth)
                    in_multiline_list = True
                inserted_space = True
            index += 1
            continue

        inserted_space = False
        if character == "(" and not in_quote:
            current_is_xy = starts_xy(index)
            if not formatted:
                formatted.append("(")
                column += 1
            elif in_xy and current_is_xy and column < _XY_COLUMN_LIMIT:
                formatted.extend((" ", "("))
                column += 2
            else:
                append_newline(list_depth, "(")
            in_xy = current_is_xy
            list_depth += 1
        elif character == ")" and not in_quote:
            if list_depth > 0:
                list_depth -= 1
            if last_non_whitespace == ")" or in_multiline_list:
                append_newline(list_depth, ")")
                in_multiline_list = False
            else:
                formatted.append(")")
                column += 1
        else:
            if character == "\\":
                backslash_count += 1
            elif character == '"' and backslash_count % 2 == 0:
                in_quote = not in_quote
            if character != "\\":
                backslash_count = 0
            formatted.append(character)
            column += 1

        last_non_whitespace = character
        index += 1

    return "".join(formatted)
