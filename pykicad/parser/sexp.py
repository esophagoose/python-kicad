from __future__ import annotations

from dataclasses import dataclass
import math
import re
from typing import Any


@dataclass(frozen=True)
class SourceSpan:
    """Character offsets of one parsed node and of its children."""

    start: int
    end: int
    children: tuple["SourceSpan", ...] = ()


class IntAtom(int):
    """An integer atom that retains its exact source spelling."""

    raw: str

    def __new__(cls, raw: str) -> "IntAtom":
        value = super().__new__(cls, int(raw, 10))
        value.raw = raw
        return value

    def __getnewargs__(self) -> tuple[str]:
        return (self.raw,)


class FloatAtom(float):
    """A floating-point atom that retains its exact source spelling."""

    raw: str

    def __new__(cls, raw: str) -> "FloatAtom":
        value = super().__new__(cls, float(raw))
        value.raw = raw
        return value

    def __getnewargs__(self) -> tuple[str]:
        return (self.raw,)


class SexpSymbol(str):
    """An explicitly unquoted s-expression atom."""

    def __new__(cls, value: str) -> "SexpSymbol":
        invalid = (
            not value
            or value.startswith("#")
            or any(character.isspace() or character in "()\"'" for character in value)
        )
        if invalid:
            raise ValueError(f"Invalid s-expression symbol {value!r}.")
        return super().__new__(cls, value)


_INTEGER_ATOM = re.compile(r"[+-]?\d+\Z")
_FLOAT_ATOM = re.compile(
    r"[+-]?(?:(?:\d+\.\d*|\.\d+)(?:[eE][+-]?\d+)?|\d+[eE][+-]?\d+)\Z"
)
_QUOTED_ESCAPES = {
    '"': '"',
    "'": "'",
    "\\": "\\",
    "n": "\n",
    "r": "\r",
    "t": "\t",
}


def _parse_atom(raw: str) -> SexpSymbol | IntAtom | FloatAtom:
    if _INTEGER_ATOM.fullmatch(raw):
        return IntAtom(raw)
    if _FLOAT_ATOM.fullmatch(raw):
        return FloatAtom(raw)
    return SexpSymbol(raw)


def sexp_fingerprint(value: Any) -> Any:
    """Identify symbols separately from strings, comparing numbers by value.

    Also handles model snapshots, whose dictionaries should compare regardless
    of insertion order. Numeric atom subclasses intentionally keep their normal
    value equality so spelling changes alone do not trigger source rewrites.
    """
    if isinstance(value, SexpSymbol):
        return (SexpSymbol, str(value))
    if isinstance(value, dict):
        return frozenset((key, sexp_fingerprint(child)) for key, child in value.items())
    if isinstance(value, (list, tuple)):
        return tuple(sexp_fingerprint(child) for child in value)
    return value


def parse_sexp(content: str) -> list[Any]:
    """Parse an s-expression, retaining symbols and numeric source spelling."""
    outer: list[Any] = []
    stack: list[list[Any]] = [outer]
    token: list[str] = []
    quote: str | None = None
    quoted: list[str] = []
    index = 0

    def flush_token() -> None:
        if token:
            stack[-1].append(_parse_atom("".join(token)))
            token.clear()

    while index < len(content):
        character = content[index]
        if quote is not None:
            if character == "\\" and index + 1 < len(content):
                following = content[index + 1]
                escaped = _QUOTED_ESCAPES.get(following)
                if escaped is not None:
                    quoted.append(escaped)
                else:
                    quoted.extend((character, following))
                index += 2
                continue
            if character == quote:
                stack[-1].append("".join(quoted))
                quoted.clear()
                quote = None
            else:
                quoted.append(character)
            index += 1
            continue

        if character in {'"', "'"}:
            flush_token()
            quote = character
        elif character == "(":
            flush_token()
            child: list[Any] = []
            stack[-1].append(child)
            stack.append(child)
        elif character == ")":
            flush_token()
            if len(stack) == 1:
                raise ValueError("Unexpected ')' in S-expression")
            stack.pop()
        elif character.isspace():
            flush_token()
        else:
            token.append(character)
        index += 1

    if quote is not None:
        raise ValueError("Unclosed quote in S-expression")
    flush_token()
    if len(stack) != 1:
        raise ValueError("Unclosed '(' in S-expression")
    if len(outer) == 1 and isinstance(outer[0], list):
        return outer[0]
    return outer


def _quote_string(value: str) -> str:
    escaped = (
        value.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\r", "\\r")
    )
    return f'"{escaped}"'


def _dump_atom(value: Any, *, first: bool) -> str:
    if isinstance(value, SexpSymbol):
        return str(value)
    if isinstance(value, str):
        return str(SexpSymbol(value)) if first else _quote_string(value)
    if isinstance(value, bool):
        raise TypeError("Boolean values must be represented by an SexpSymbol.")
    if isinstance(value, int):
        return getattr(value, "raw", str(value))
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("S-expression floats must be finite.")
        return getattr(value, "raw", repr(value))
    raise TypeError(f"Unsupported s-expression value {value!r}.")


def dump_sexp(value: list[Any], *, indent: int = 2) -> str:
    """Serialize a nested list as a KiCad-compatible s-expression."""
    if indent < 0:
        raise ValueError("indent must be zero or greater.")

    def render(item: Any, level: int, *, first: bool = False) -> str:
        if not isinstance(item, list):
            return _dump_atom(item, first=first)
        if not item:
            return "()"

        rendered = ["(", render(item[0], level, first=True)]
        for child in item[1:]:
            if isinstance(child, list) and indent:
                rendered.extend(("\n", " " * ((level + 1) * indent)))
            else:
                rendered.append(" ")
            rendered.append(render(child, level + 1))
        rendered.append(")")
        return "".join(rendered)

    return render(value, 0)
