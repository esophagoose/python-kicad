"""Parse KiCad custom design rule (``.kicad_dru``) files.

Rule files follow KiCad's DSN lexer rather than the board file conventions: a
line whose first non-blank character is ``#`` is a comment, only double quotes
delimit strings, a string ends on the line where it starts, and a file holds a
sequence of top-level clauses instead of a single root list.
"""

from __future__ import annotations

from typing import Any, Iterator

from pydantic import BaseModel

from pykicad.models.design_rules import Constraint, DesignRules, Rule
from pykicad.parser.sexp import SexpSymbol, SourceSpan, _parse_atom


_WHITESPACE = frozenset(" \t\r\n\0")
_SEPARATORS = _WHITESPACE | {"(", ")"}
_SIMPLE_ESCAPES = {
    '"': '"',
    "\\": "\\",
    "a": "\a",
    "b": "\b",
    "f": "\f",
    "n": "\n",
    "r": "\r",
    "t": "\t",
    "v": "\v",
}
_HEX_DIGITS = frozenset("0123456789abcdefABCDEF")
_OCTAL_DIGITS = frozenset("01234567")
_LIMITS = ("min", "opt", "max")


def _line_number(content: str, offset: int) -> int:
    return content.count("\n", 0, offset) + 1


def _take(content: str, start: int, allowed: frozenset[str], limit: int) -> str:
    end = start
    while end < len(content) and end - start < limit and content[end] in allowed:
        end += 1
    return content[start:end]


def _read_string(content: str, start: int) -> tuple[str, int]:
    """Decode a quoted string the way KiCad does, returning it and its end."""

    decoded = bytearray()
    index = start + 1
    while index < len(content):
        character = content[index]
        if character == '"':
            return decoded.decode("utf-8", errors="replace"), index + 1
        if character == "\n":
            break
        if character != "\\" or index + 1 >= len(content):
            decoded += character.encode("utf-8")
            index += 1
            continue

        following = content[index + 1]
        if following in _SIMPLE_ESCAPES:
            decoded += _SIMPLE_ESCAPES[following].encode("utf-8")
            index += 2
        elif following == "x":
            digits = _take(content, index + 2, _HEX_DIGITS, 2)
            decoded += bytes([int(digits, 16)]) if digits else b"x"
            index += 2 + len(digits)
        else:
            digits = _take(content, index + 1, _OCTAL_DIGITS, 3)
            if digits:
                decoded.append(int(digits, 8) & 0xFF)
                index += 1 + len(digits)
            else:
                # KiCad keeps a lone backslash and reads the next character normally.
                decoded += b"\\"
                index += 1

    raise ValueError(
        f"Unterminated quoted string at line {_line_number(content, start)}"
    )


def _tokens(content: str) -> Iterator[tuple[str, Any, int, int]]:
    """Yield ``(kind, value, start, end)`` for parentheses and atoms."""

    index = 0
    at_line_start = True
    while index < len(content):
        character = content[index]
        if character == "\n":
            at_line_start = True
            index += 1
        elif character in _WHITESPACE:
            index += 1
        elif character == "#" and at_line_start:
            newline = content.find("\n", index)
            index = len(content) if newline < 0 else newline
        else:
            at_line_start = False
            start = index
            if character in "()":
                index += 1
                yield character, None, start, index
            elif character == '"':
                text, index = _read_string(content, start)
                yield "atom", text, start, index
            else:
                while index < len(content) and content[index] not in _SEPARATORS:
                    index += 1
                raw = content[start:index]
                try:
                    atom: Any = _parse_atom(raw)
                except ValueError:
                    # KiCad allows quotes inside bare tokens; keep the text, which
                    # writes back quoted and reads the same in every rule clause.
                    atom = raw
                yield "atom", atom, start, index


def parse_design_rules_sexp(content: str) -> tuple[list[Any], SourceSpan]:
    """Return the top-level clauses and a document span holding their spans."""

    frames: list[tuple[list[Any], list[SourceSpan], int]] = [([], [], 0)]
    for kind, value, start, end in _tokens(content):
        if kind == "(":
            frames.append(([], [], start))
        elif kind == ")":
            if len(frames) == 1:
                raise ValueError(
                    f"Unexpected ')' at line {_line_number(content, start)}"
                )
            values, spans, list_start = frames.pop()
            frames[-1][0].append(values)
            frames[-1][1].append(SourceSpan(list_start, end, tuple(spans)))
        else:
            frames[-1][0].append(value)
            frames[-1][1].append(SourceSpan(start, end))

    if len(frames) > 1:
        line = _line_number(content, frames[-1][2])
        raise ValueError(f"Unclosed '(' opened at line {line}")
    forms, spans, _ = frames[0]
    return forms, SourceSpan(0, len(content), tuple(spans))


def looks_like_design_rules(content: str) -> bool:
    """Whether the first clause of ``content`` is ``version`` or ``rule``."""

    tokens = _tokens(content)
    try:
        first = next(tokens, None)
        second = next(tokens, None)
    except ValueError:
        return False
    return (
        first is not None
        and second is not None
        and first[0] == "("
        and isinstance(second[1], SexpSymbol)
        and second[1] in {"version", "rule"}
    )


def _keyword(node: list[Any]) -> str:
    if not node or not isinstance(node[0], SexpSymbol):
        raise ValueError("Expected a keyword after '('")
    return str(node[0])


def _text(value: Any, description: str) -> str:
    if isinstance(value, list):
        raise ValueError(f"Expected {description}, found a list")
    raw = getattr(value, "raw", None)
    return raw if raw is not None else str(value)


def _single_text(node: list[Any], description: str) -> str:
    if len(node) != 2:
        raise ValueError(f"'{node[0]}' expects exactly one {description}")
    return _text(node[1], description)


def _set_once(data: dict[str, Any], key: str, value: Any, owner: str) -> None:
    if key in data:
        raise ValueError(f"{owner} has more than one '{key}' clause")
    data[key] = value


def _add_unknown(
    data: dict[str, Any], node: list[Any], model_type: type[BaseModel]
) -> None:
    keyword = _keyword(node)
    if keyword in model_type.model_fields:
        raise ValueError(f"Unexpected '{keyword}' clause")
    data.setdefault(keyword, []).append(node[1:])


def _parse_constraint(node: list[Any]) -> Constraint:
    if len(node) < 2 or isinstance(node[1], list):
        raise ValueError("constraint is missing its type")
    data: dict[str, Any] = {
        "type": _text(node[1], "a constraint type"),
        "arguments": [],
    }
    owner = f"constraint '{data['type']}'"
    for child in node[2:]:
        if not isinstance(child, list):
            data["arguments"].append(_text(child, "an argument"))
            continue
        keyword = _keyword(child)
        if keyword in _LIMITS:
            _set_once(data, keyword, _single_text(child, "value"), owner)
        elif keyword == "within_diff_pairs":
            if len(child) != 1:
                raise ValueError("'within_diff_pairs' takes no arguments")
            _set_once(data, keyword, True, owner)
        else:
            _add_unknown(data, child, Constraint)
    return Constraint.model_validate(data)


def _parse_rule(node: list[Any]) -> Rule:
    if len(node) < 2 or isinstance(node[1], list):
        raise ValueError("rule is missing its name")
    data: dict[str, Any] = {"name": _text(node[1], "a rule name"), "constraints": []}
    owner = f"rule '{data['name']}'"
    for child in node[2:]:
        if not isinstance(child, list):
            raise ValueError(f"Unexpected value {child!r} in {owner}")
        keyword = _keyword(child)
        if keyword == "constraint":
            data["constraints"].append(_parse_constraint(child))
        elif keyword in {"layer", "condition", "severity"}:
            _set_once(data, keyword, _single_text(child, "value"), owner)
        else:
            _add_unknown(data, child, Rule)
    return Rule.model_validate(data)


def _parse_version(node: list[Any]) -> int | float:
    if (
        len(node) != 2
        or isinstance(node[1], bool)
        or not isinstance(node[1], (int, float))
    ):
        raise ValueError("'version' expects a number")
    return node[1]


def design_rules_from_sexp(
    forms: list[Any], spans: SourceSpan | None = None, content: str = ""
) -> DesignRules:
    """Build a model from parsed top-level clauses.

    When ``spans`` and ``content`` are given, errors name the line of the
    clause that caused them.
    """

    data: dict[str, Any] = {"version": None, "rules": []}
    seen_version = False
    for index, form in enumerate(forms):
        try:
            if not isinstance(form, list):
                raise ValueError(f"Expected '(' before {form!r}")
            keyword = _keyword(form)
            if keyword == "version":
                if seen_version:
                    raise ValueError("Document has more than one 'version' clause")
                data["version"] = _parse_version(form)
                seen_version = True
            elif keyword == "rule":
                data["rules"].append(_parse_rule(form))
            else:
                _add_unknown(data, form, DesignRules)
        except ValueError as error:
            if spans is None:
                raise
            line = _line_number(content, spans.children[index].start)
            raise ValueError(f"Line {line}: {error}") from error
    return DesignRules.model_validate(data)


def parse_design_rules(content: str) -> DesignRules:
    """Parse the text of a ``.kicad_dru`` file."""

    forms, spans = parse_design_rules_sexp(content)
    return design_rules_from_sexp(forms, spans, content)
