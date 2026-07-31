from __future__ import annotations

import pytest

from pykicad.parser.sexp import (
    FloatAtom,
    IntAtom,
    SexpSymbol,
    dump_sexp,
    parse_sexp,
)


def test_parse_sexp_preserves_numeric_spelling() -> None:
    parsed = parse_sexp("(root 001 9.00 5E68)")

    assert parsed == ["root", 1, 9.0, 5e68]
    assert isinstance(parsed[1], IntAtom)
    assert isinstance(parsed[2], FloatAtom)
    assert isinstance(parsed[3], FloatAtom)
    assert parsed[1].raw == "001"
    assert parsed[2].raw == "9.00"
    assert parsed[3].raw == "5E68"


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("(root", r"Unclosed '\('"),
        ("(root))", r"Unexpected '\)'"),
        ('(root "value)', "Unclosed quote"),
    ],
)
def test_parse_sexp_rejects_malformed_input(content: str, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        parse_sexp(content)


def test_dump_sexp_quotes_strings_and_round_trips_escapes() -> None:
    expression = [
        "gr_text",
        'Line 1\nLine "2"',
        ["at", 12.5, -3],
        ["layer", "B.SilkS"],
        ["effects", ["font", ["size", 1.0, 1.0]]],
    ]

    rendered = dump_sexp(expression)

    assert rendered == (
        '(gr_text "Line 1\\nLine \\"2\\""\n'
        "  (at 12.5 -3)\n"
        '  (layer "B.SilkS")\n'
        "  (effects\n"
        "    (font\n"
        "      (size 1.0 1.0))))"
    )
    assert parse_sexp(rendered) == expression


def test_dump_sexp_supports_explicit_unquoted_values() -> None:
    expression = ["flag", SexpSymbol("yes")]

    assert dump_sexp(expression) == "(flag yes)"


def test_dump_sexp_rejects_invalid_values() -> None:
    with pytest.raises(TypeError, match="Boolean"):
        dump_sexp(["flag", True])
    with pytest.raises(ValueError, match="finite"):
        dump_sexp(["value", float("inf")])
    with pytest.raises(ValueError, match="Invalid"):
        SexpSymbol("not a symbol")
    with pytest.raises(ValueError, match="Invalid"):
        SexpSymbol("#comment")
