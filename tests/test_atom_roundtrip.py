from __future__ import annotations

from pathlib import Path
import shutil
import subprocess

import pytest

from pykicad import (
    Footprint,
    PcbBuilder,
    read_from_file,
    read_from_string,
    write_to_file,
    write_to_string,
)
from pykicad.models.base import Point
from pykicad.models.pcb import (
    Hatch,
    HatchStyle,
    Position,
    Stackup,
    StackupLayer,
    Zone,
    ZoneFill,
)
from pykicad.parser.sexp import SexpSymbol, dump_sexp, parse_sexp
from pykicad.writer.formatter import format_kicad_sexp


CUSTOM_PAD = Path(__file__).resolve().parents[1] / "testdata" / "custom_pad.kicad_mod"


def test_parser_and_both_formatters_distinguish_symbols_from_quoted_strings() -> None:
    source = '(tokens outline "outline" yes "yes" no "no")'
    parsed = parse_sexp(source)

    for index in (1, 3, 5):
        assert isinstance(parsed[index], SexpSymbol)
        assert type(parsed[index + 1]) is str
    assert dump_sexp(parsed, indent=0) == source
    assert format_kicad_sexp(parsed) == source


@pytest.mark.parametrize("clearance", ["outline", "convexhull"])
@pytest.mark.parametrize("anchor", ["rect", "circle"])
def test_custom_pad_keywords_survive_model_and_board_placement(
    tmp_path: Path, clearance: str, anchor: str
) -> None:
    source = (
        CUSTOM_PAD.read_text(encoding="utf-8")
        .replace("clearance outline", f"clearance {clearance}")
        .replace("anchor rect", f"anchor {anchor}")
    )
    footprint_path = tmp_path / "custom.kicad_mod"
    footprint_path.write_text(source, encoding="utf-8")
    document = read_from_file(footprint_path)
    assert isinstance(document.model, Footprint)
    options = getattr(document.model.pads[0], "options")
    assert isinstance(options["clearance"], SexpSymbol)
    assert isinstance(options["anchor"], SexpSymbol)
    assert write_to_string(document) == source

    board_document = read_from_string(write_to_string(PcbBuilder.create().build()))
    PcbBuilder(board_document.model).add_footprint_file(
        footprint_path, reference="U1", at=Position(x=10, y=10)
    )
    for output in (
        dump_sexp(parse_sexp(source)),
        format_kicad_sexp(parse_sexp(source)),
        write_to_string(document.model),
        write_to_string(board_document.model),
        write_to_string(board_document),
    ):
        assert f"(clearance {clearance})" in output
        assert f"(anchor {anchor})" in output


def test_unmodeled_strings_keep_quotes_without_keyword_guessing() -> None:
    source = """(footprint "Test" (layer "F.Cu")
      (custom "yes"
        (type "solid") (mode "yes") (shape "rect") (fill "yes")
        (style "no") (attr "smd") (label "no")
        (tokens yes "yes" no "no" outline "outline")))"""
    document = read_from_string(source)

    output = write_to_string(document.model)

    for fragment in (
        '(custom "yes"',
        '(type "solid")',
        '(mode "yes")',
        '(shape "rect")',
        '(fill "yes")',
        '(style "no")',
        '(attr "smd")',
        '(label "no")',
        '(tokens yes "yes" no "no" outline "outline")',
    ):
        assert fragment in output


@pytest.mark.parametrize("original", ['"outline"', "outline"])
def test_quote_only_edits_are_detected_and_patch_only_the_changed_atom(
    original: str,
) -> None:
    source = f'(footprint "Test" (layer "F.Cu") (custom (value {original})))\n'
    document = read_from_string(source)
    custom = getattr(document.model, "custom")
    initial = custom["value"]
    assert not document.is_modified

    replacement = '"outline"' if original == "outline" else "outline"
    custom["value"] = "outline" if original == "outline" else SexpSymbol("outline")

    assert document.is_modified
    assert write_to_string(document) == source.replace(
        f"(value {original})", f"(value {replacement})"
    )

    custom["value"] = initial
    assert not document.is_modified
    assert write_to_string(document) == source


def test_source_validation_rejects_a_dropped_quote_only_edit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    document = read_from_string('(footprint "Test" (custom outline))')
    document.model.custom = "outline"
    monkeypatch.setattr(
        "pykicad.writer.pcb.rewrite_source", lambda source, old, new: source
    )

    with pytest.raises(ValueError, match="applying every model change"):
        write_to_string(document)


def _board_with_zone_smoothing() -> PcbBuilder:
    builder = PcbBuilder.create()
    builder.model.zone.append(
        Zone(
            layer="F.Cu",
            hatch=Hatch(style=HatchStyle.EDGE, pitch=0.5),
            min_thickness=0.25,
            fill=ZoneFill(smoothing="chamfer", radius=0.2),
            polygon=[
                Point(x=0, y=0),
                Point(x=20, y=0),
                Point(x=20, y=20),
                Point(x=0, y=20),
            ],
        )
    )
    return builder


def test_modeled_zone_keywords_remain_unquoted_after_reparsing_and_editing() -> None:
    source = write_to_string(_board_with_zone_smoothing().build())
    document = read_from_string(source)

    assert "(smoothing chamfer)" in source
    assert "(smoothing chamfer)" in write_to_string(document.model)

    document.model.zone[0].fill.smoothing = "fillet"

    assert write_to_string(document) == source.replace(
        "(smoothing chamfer)", "(smoothing fillet)"
    )


def test_keyword_rules_are_specific_to_the_modeled_field() -> None:
    builder = PcbBuilder.create()
    builder.model.setup.stackup = Stackup(
        layers=[StackupLayer(name="dielectric 1", type="prepreg")],
        edge_connector="bevelled",
    )

    output = write_to_string(builder.build())

    assert '(type "prepreg")' in output
    assert "(edge_connector bevelled)" in output


def test_kicad_loads_custom_pad_and_smoothed_zone(tmp_path: Path) -> None:
    executable = shutil.which("kicad-cli")
    if executable is None:
        pytest.skip("kicad-cli is not installed")

    builder = _board_with_zone_smoothing()
    builder.add_footprint_file(CUSTOM_PAD, reference="U1", at=Position(x=10, y=10))
    output = write_to_file(builder.build(), tmp_path / "custom.kicad_pcb")
    positions = tmp_path / "custom.pos"
    result = subprocess.run(
        [executable, "pcb", "export", "pos", "-o", str(positions), str(output)],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert positions.is_file()
