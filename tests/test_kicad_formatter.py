from __future__ import annotations

import pytest

from pykicad.parser.sexp import FloatAtom, IntAtom, SexpSymbol, parse_sexp
from pykicad.writer.formatter import (
    format_kicad_atom,
    format_kicad_number,
    format_kicad_sexp,
)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0.0, "0"),
        (-0.0, "0"),
        (1.0, "1"),
        (-2.0, "-2"),
        (1.05, "1.05"),
        (0.00001523, "0.00001523"),
        (0.00000000000000001523, "0"),
        (-0.00000000000000001523, "0"),
        (623523.0, "623523"),
        (1.23456789012, "1.23456789"),
    ],
)
def test_format_kicad_number_matches_kicad_double_spelling(
    value: float, expected: str
) -> None:
    assert format_kicad_number(value) == expected


@pytest.mark.parametrize("value", [float("inf"), float("-inf"), float("nan")])
def test_format_kicad_number_rejects_non_finite_values(value: float) -> None:
    with pytest.raises(ValueError, match="finite"):
        format_kicad_number(value)


def test_format_kicad_atom_normalizes_preserved_numeric_atoms() -> None:
    parsed = parse_sexp("(value 001 9.00)")
    assert isinstance(parsed[1], IntAtom)
    assert isinstance(parsed[2], FloatAtom)

    assert format_kicad_atom(parsed[1]) == "1"
    assert format_kicad_atom(parsed[2]) == "9"


def test_format_kicad_sexp_uses_tabs_and_aligned_multiline_closings() -> None:
    expression = [
        SexpSymbol("gr_line"),
        [SexpSymbol("start"), 0.0, 0.0],
        [SexpSymbol("end"), 1.0, 1.0],
        [
            SexpSymbol("stroke"),
            [SexpSymbol("width"), 0.1],
            [SexpSymbol("type"), SexpSymbol("default")],
        ],
        [SexpSymbol("layer"), "Dwgs.User"],
    ]

    assert format_kicad_sexp(expression) == (
        "(gr_line\n"
        "\t(start 0 0)\n"
        "\t(end 1 1)\n"
        "\t(stroke\n"
        "\t\t(width 0.1)\n"
        "\t\t(type default)\n"
        "\t)\n"
        '\t(layer "Dwgs.User")\n'
        ")"
    )


def test_format_kicad_sexp_supports_source_indentation_and_newlines() -> None:
    expression = [
        SexpSymbol("root"),
        [SexpSymbol("child"), [SexpSymbol("value"), 1.0]],
    ]

    assert (
        format_kicad_sexp(
            expression,
            indent_unit="  ",
            newline="\r\n",
            base_indent="    ",
        )
        == "(root\r\n      (child\r\n        (value 1)\r\n      )\r\n    )"
    )


def test_format_kicad_sexp_packs_xy_lists_through_column_limit() -> None:
    expression = [
        SexpSymbol("pts"),
        *[[SexpSymbol("xy"), float(index), float(index + 1)] for index in range(12)],
    ]

    rendered = format_kicad_sexp(expression)

    assert rendered == (
        "(pts\n"
        "\t(xy 0 1) (xy 1 2) (xy 2 3) (xy 3 4) (xy 4 5) (xy 5 6) "
        "(xy 6 7) (xy 7 8) (xy 8 9) (xy 9 10) (xy 10 11)\n"
        "\t(xy 11 12)\n"
        ")"
    )


def test_format_kicad_sexp_wraps_long_atom_lists() -> None:
    expression = [
        SexpSymbol("members"),
        *[f"member-{index:02d}" for index in range(12)],
    ]

    rendered = format_kicad_sexp(expression)

    assert rendered == (
        '(members "member-00" "member-01" "member-02" "member-03" '
        '"member-04" "member-05"\n'
        '\t"member-06" "member-07" "member-08" "member-09" "member-10" '
        '"member-11"\n'
        ")"
    )


def test_format_kicad_sexp_preserves_quotes_escapes_and_symbols() -> None:
    expression = [
        SexpSymbol("property"),
        "Name",
        'Line 1\nLine "2"',
        SexpSymbol("yes"),
    ]

    assert format_kicad_sexp(expression) == (
        '(property "Name" "Line 1\\nLine \\"2\\"" yes)'
    )


@pytest.mark.parametrize(
    "options",
    [
        {"indent_unit": ""},
        {"indent_unit": "x"},
        {"indent_unit": "\v"},
        {"newline": "\r"},
        {"base_indent": "prefix"},
    ],
)
def test_format_kicad_sexp_rejects_invalid_format_options(
    options: dict[str, str],
) -> None:
    with pytest.raises(ValueError):
        format_kicad_sexp([SexpSymbol("root")], **options)


def test_format_kicad_sexp_rejects_boolean_atoms() -> None:
    with pytest.raises(TypeError, match="Boolean"):
        format_kicad_sexp([SexpSymbol("value"), True])
