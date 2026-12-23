from __future__ import annotations

import difflib
from pathlib import Path
import shutil
import subprocess
from typing import Any

import pytest
from pydantic import BaseModel

from pykicad import (
    BoardSide,
    Footprint,
    FootprintBuilder,
    Pcb,
    PcbBuilder,
    read_from_file,
    read_from_string,
    text_effects,
    write_to_file,
    write_to_string,
)
from pykicad.models.base import Point
from pykicad.models.pcb import (
    FpText,
    GraphicArc,
    GraphicLine,
    Justify,
    LinePrimitive,
    NetRef,
    Pad,
    Position,
    RectPrimitive,
    Size,
    Stroke,
    TrackVia,
)


def test_new_kicad_10_board_serializes_and_reparses() -> None:
    board = PcbBuilder.create(generator="test", copper_layer_count=4).build()
    board.graphic_item.append(
        GraphicLine(
            start=Point(x=0, y=0),
            end=Point(x=10, y=0),
            stroke=Stroke(width=0.1, type="default"),
            layer="Edge.Cuts",
        )
    )
    board.track.append(
        TrackVia(
            at=Position(x=5, y=5),
            size=0.6,
            drill=0.3,
            layers=["F.Cu", "B.Cu"],
            keep_end_layers=False,
            locked=True,
        )
    )

    content = write_to_string(board)
    reparsed = read_from_string(content).model

    assert "\n\t(general" in content
    assert "\n  (general" not in content
    assert "\t\t(start 0 0)" in content
    assert "0.0" not in content
    assert isinstance(reparsed, Pcb)
    assert reparsed.version == 20260206
    assert [layer.name for layer in reparsed.layers[:4]] == [
        "F.Cu",
        "In1.Cu",
        "In2.Cu",
        "B.Cu",
    ]
    assert len(reparsed.graphic_item) == 1
    assert reparsed.track[0].locked is True
    assert reparsed.track[0].keep_end_layers is False


def test_standalone_footprint_serializes_and_reparses() -> None:
    footprint = Footprint(
        name="Test:Part",
        layer="F.Cu",
        fp_line=[
            LinePrimitive(
                start=Point(x=-1, y=0),
                end=Point(x=1, y=0),
                stroke=Stroke(width=0.12, type="default"),
                layer="F.SilkS",
            )
        ],
        fp_rect=[
            RectPrimitive(
                start=Point(x=-1, y=-1),
                end=Point(x=1, y=1),
                width=0.12,
                stroke=Stroke(width=0.12, type="default"),
                layer="F.SilkS",
            )
        ],
        pads=[
            Pad(
                number="1",
                pad_type="smd",
                shape="rect",
                at=Position(x=0, y=0),
                size=Size(width=1, height=1),
                layers=["F.Cu", "F.Mask", "F.Paste"],
            )
        ],
    )

    reparsed = read_from_string(write_to_string(footprint)).model

    assert isinstance(reparsed, Footprint)
    assert reparsed.name == "Test:Part"
    assert len(reparsed.fp_line) == 1
    assert reparsed.fp_rect[0].width == 0.12
    assert reparsed.fp_rect[0].stroke is not None
    assert reparsed.pads[0].number == "1"


def test_modified_fixture_uses_structured_writer(tmp_path: Path) -> None:
    source_path = Path("testdata/STM32F4_REV2.kicad_pcb")
    source = source_path.read_text(encoding="utf-8")
    document = read_from_file(source_path)
    board = document.model
    assert isinstance(board, Pcb)
    original_graphics = len(board.graphic_item)
    board.graphic_item.append(
        GraphicLine(
            start=Point(x=0, y=0),
            end=Point(x=1, y=1),
            stroke=Stroke(width=0.1, type="default"),
            layer="Dwgs.User",
        )
    )

    output = write_to_file(document, tmp_path / "modified.kicad_pcb")
    output_text = output.read_text(encoding="utf-8")
    reparsed = read_from_file(output).model

    assert isinstance(reparsed, Pcb)
    assert len(reparsed.graphic_item) == original_graphics + 1
    assert len(reparsed.footprint) == len(board.footprint)
    assert len(reparsed.track) == len(board.track)
    assert len(reparsed.zone) == len(board.zone)

    changes = [
        opcode
        for opcode in difflib.SequenceMatcher(
            None,
            source.splitlines(),
            output_text.splitlines(),
            autojunk=False,
        ).get_opcodes()
        if opcode[0] != "equal"
    ]
    assert len(changes) == 1
    operation, source_start, source_end, output_start, output_end = changes[0]
    assert operation == "insert"
    assert source_start == source_end
    assert output_end - output_start == 9
    inserted = output_text.splitlines()[output_start:output_end]
    assert inserted == [
        "\t(gr_line",
        "\t\t(start 0 0)",
        "\t\t(end 1 1)",
        "\t\t(stroke",
        "\t\t\t(width 0.1)",
        "\t\t\t(type default)",
        "\t\t)",
        '\t\t(layer "Dwgs.User")',
        "\t)",
    ]


def test_replacing_one_graphic_with_two_rewrites_only_that_graphic() -> None:
    source = Path("testdata/STM32F4_REV2.kicad_pcb").read_text(encoding="utf-8")
    document = read_from_string(source)
    board = document.model
    assert isinstance(board, Pcb)
    index = next(
        position
        for position, item in enumerate(board.graphic_item)
        if isinstance(item, GraphicLine)
    )
    replacements = [
        GraphicLine(
            start=Point(x=x, y=x + 1),
            end=Point(x=x + 2, y=x + 3),
            stroke=Stroke(width=0.1, type="default"),
            layer="Dwgs.User",
        )
        for x in (1, 5)
    ]
    board.graphic_item[index : index + 1] = replacements

    output = write_to_string(document)
    reparsed = read_from_string(output).model

    assert isinstance(reparsed, Pcb)
    assert reparsed.graphic_item[index : index + 2] == replacements
    # Board-level lines are the first top-level gr_line blocks in the source.
    start = source.index("\n\t(gr_line") + 1
    end = source.index("\n\t)\n", start) + len("\n\t)\n")
    assert output.startswith(source[:start])
    assert output.endswith(source[end:])


def test_modified_nested_value_changes_only_its_source_atom() -> None:
    source = Path("testdata/STM32F4_REV2.kicad_pcb").read_text(encoding="utf-8")
    document = read_from_string(source)
    board = document.model
    assert isinstance(board, Pcb)

    board.footprint[0].property[0].value = "C99"
    output = write_to_string(document)

    changed_lines = [
        opcode
        for opcode in difflib.SequenceMatcher(
            None,
            source.splitlines(),
            output.splitlines(),
            autojunk=False,
        ).get_opcodes()
        if opcode[0] != "equal"
    ]
    assert changed_lines == [("replace", 93, 94, 93, 94)]
    assert '\t\t(property "Reference" "C99"' in output
    assert read_from_string(output).model.model_dump(
        mode="python", by_alias=True
    ) == board.model_dump(mode="python", by_alias=True)


def test_modified_float_uses_kicad_precision_without_reformatting_document() -> None:
    source = """(kicad_pcb
\t(version 20240101)
\t(generator pcbnew)
\t(general
\t\t(thickness 1.6)
\t)
)
"""
    document = read_from_string(source)
    board = document.model
    assert isinstance(board, Pcb)
    assert board.general is not None
    board.general.thickness = 1.23456789012

    output = write_to_string(document)

    assert output == source.replace("1.6", "1.23456789")
    reparsed = read_from_string(output).model
    assert isinstance(reparsed, Pcb)
    assert reparsed.general is not None
    assert reparsed.general.thickness == 1.23456789


def test_unchanged_high_precision_float_remains_byte_exact() -> None:
    source = """(kicad_pcb
\t(version 20240101)
\t(generator pcbnew)
\t(general
\t\t(thickness 1.23456789012)
\t)
)
"""

    assert write_to_string(read_from_string(source)) == source


def test_modified_board_preserves_crlf_outside_changed_atom() -> None:
    source = "(kicad_pcb\r\n  (version 20240101)\r\n  (generator pcbnew)\r\n)\r\n"
    document = read_from_string(source)
    board = document.model
    assert isinstance(board, Pcb)
    board.version = 20240102

    assert write_to_string(document) == source.replace("20240101", "20240102")


def test_inserted_content_matches_space_indented_source() -> None:
    source = """(kicad_pcb
  (version 20240101)
  (generator pcbnew)
)
"""
    document = read_from_string(source)
    board = document.model
    assert isinstance(board, Pcb)
    board.graphic_item.append(
        GraphicLine(
            start=Point(x=0, y=0),
            end=Point(x=1, y=1),
            stroke=Stroke(width=0.1, type="default"),
            layer="Dwgs.User",
        )
    )

    output = write_to_string(document)

    assert "\n  (gr_line\n    (start 0 0)" in output
    assert "\n\t(gr_line" not in output


def test_unchanged_board_preserves_crlf_line_endings(tmp_path: Path) -> None:
    source = b"(kicad_pcb\r\n  (version 20240101)\r\n  (generator pcbnew)\r\n)\r\n"
    source_path = tmp_path / "source.kicad_pcb"
    output_path = tmp_path / "output.kicad_pcb"
    source_path.write_bytes(source)

    document = read_from_file(source_path)
    write_to_file(document, output_path)

    assert output_path.read_bytes() == source


def test_unchanged_board_preserves_empty_layers_and_setup() -> None:
    source = '(kicad_pcb (version 20240108) (generator "test") (layers) (setup))\n'

    document = read_from_string(source)
    board = document.model

    assert isinstance(board, Pcb)
    assert board.layers == []
    assert board.setup is not None
    assert write_to_string(document) == source


def test_modified_board_preserves_stackup_sublayers_and_repeated_raw_tags() -> None:
    source = """(kicad_pcb
  (version 20240108)
  (generator "test")
  (layers (0 "F.Cu" signal) (2 "B.Cu" signal))
  (setup
    (stackup
      (layer "F.SilkS" (type "Top Silk Screen"))
      (layer "dielectric 1"
        (type "prepreg")
        (thickness 0.1 locked)
        (material "2116")
        (epsilon_r 4.2)
        (loss_tangent 0.02) addsublayer
        (thickness 0.2 locked)
        (material "7628")
        (epsilon_r 4.4)
        (loss_tangent 0.03))))
  (net_class "Default" "test"
    (add_net "GND")
    (add_net "+3V3")
    (add_net "SIGNAL")))
"""
    document = read_from_string(source)
    board = document.model
    assert isinstance(board, Pcb)
    board.graphic_item.append(
        GraphicLine(
            start=Point(x=0, y=0),
            end=Point(x=1, y=1),
            stroke=Stroke(width=0.1, type="default"),
            layer="Dwgs.User",
        )
    )

    reparsed = read_from_string(write_to_string(document)).model

    assert reparsed.model_dump(mode="python", by_alias=True) == board.model_dump(
        mode="python", by_alias=True
    )


def test_kicad_cli_accepts_constructed_board(tmp_path: Path) -> None:
    executable = shutil.which("kicad-cli")
    if executable is None:
        pytest.skip("kicad-cli is not installed")

    builder = PcbBuilder.create(generator="python-kicad")
    board = builder.build()
    board.graphic_item.append(
        GraphicLine(
            start=Point(x=0, y=0),
            end=Point(x=10, y=0),
            stroke=Stroke(width=0.1, type="default"),
            layer="Edge.Cuts",
        )
    )
    template_path = tmp_path / "Reusable.kicad_mod"
    _write_footprint_template(template_path)
    builder.add_footprint_file(
        template_path,
        reference="U1",
        at=Position(x=2, y=2),
        pad_nets={"1": "GND"},
    )
    builder.add_footprint_file(
        template_path,
        reference="U2",
        at=Position(x=8, y=2),
        side=BoardSide.BACK,
        pad_nets={"2": "VCC"},
    )
    output = write_to_file(board, tmp_path / "constructed.kicad_pcb")
    positions = tmp_path / "constructed.pos"
    result = subprocess.run(
        [executable, "pcb", "export", "pos", "-o", str(positions), str(output)],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert positions.is_file()


def test_footprint_authoring_handles_metadata_properties_and_placement() -> None:
    source = """(footprint "Test:Part"
  (version 20240108)
  (generator "test")
  (layer "F.Cu")
  (fp_text reference "REF**" (at 2 1 15) (layer "F.SilkS"))
  (fp_line (start 1 0) (end 3 0) (stroke (width 0.12) (type default)) (layer "F.SilkS"))
  (pad "1" smd rect (at 1 2 10) (size 2 4) (layers "F.Cu" "F.Mask" "F.Paste")))
"""
    parsed = read_from_string(source).model
    assert isinstance(parsed, Footprint)

    builder = FootprintBuilder(parsed).for_board()
    footprint = builder.build()
    assert parsed.model_extra is not None and "version" in parsed.model_extra
    assert footprint.model_extra is not None and "version" not in footprint.model_extra
    assert isinstance(builder.reference, FpText)

    builder.set_reference(
        "U1",
        effects=text_effects(justify=Justify(vertical="bottom")),
    )
    builder.set_property("MPN", "ABC-123", hide=True)
    assert builder.reference is not None
    assert builder.reference.value == "U1"
    assert builder.get_property("MPN").hide is True  # type: ignore[union-attr]
    assert builder.pad_bounds() == (0.0, 0.0, 2.0, 4.0)

    builder.place(Position(x=10, y=20, angle=90), side=BoardSide.BACK)
    assert footprint.layer == "B.Cu"
    assert footprint.fp_line[0].start == Point(x=-1, y=0)
    assert footprint.pads[0].at == Position(x=-1, y=2, angle=-10)
    assert footprint.pads[0].layers == ["B.Cu", "B.Mask", "B.Paste"]
    assert builder.reference.effects.justify.mirror is True  # type: ignore[union-attr]

    builder.place(Position(x=0, y=0), side=BoardSide.FRONT)
    assert footprint.fp_line[0].start == Point(x=1, y=0)
    assert footprint.pads[0].layers == ["F.Cu", "F.Mask", "F.Paste"]


def test_board_authoring_owns_net_versions_layers_and_common_items() -> None:
    builder = PcbBuilder.create(version=20240108, copper_layer_count=4)
    board = builder.build()
    first = builder.ensure_net("GND")
    second = builder.ensure_net("GND")

    assert first == second
    assert first.code == 1
    assert len(board.net) == 1
    assert builder.copper_layer(3).name == "In2.Cu"

    arc = builder.add_graphic_arc(
        Point(x=0, y=1),
        Point(x=0.3, y=0.3),
        Point(x=1, y=0),
        layer="Edge.Cuts",
        width=0.05,
    )
    builder.add_graphic_rect(Point(x=0, y=0), Point(x=10, y=10), layer="Edge.Cuts")
    builder.add_graphic_text("Assembly", Position(x=1, y=1), layer="F.Fab")
    builder.add_via(Position(x=2, y=2), size=0.6, drill=0.3, net=first)
    builder.add_zone(
        [
            Point(x=0, y=0),
            Point(x=10, y=0),
            Point(x=10, y=10),
            Point(x=0, y=10),
        ],
        layer="B.Cu",
        net=first,
    )

    reparsed = read_from_string(write_to_string(board)).model
    assert isinstance(reparsed, Pcb)
    assert arc is board.graphic_item[0]
    assert arc.stroke == Stroke(width=0.05)
    assert arc.uuid is not None
    assert isinstance(reparsed.graphic_item[0], GraphicArc)
    assert reparsed.graphic_item[0].start == Point(x=0, y=1)
    assert reparsed.graphic_item[0].mid == Point(x=0.3, y=0.3)
    assert reparsed.graphic_item[0].end == Point(x=1, y=0)
    assert reparsed.graphic_item[0].layer == "Edge.Cuts"
    assert reparsed.net[0].name == "GND"
    assert reparsed.track[0].net == 1
    assert reparsed.zone[0].net == 1

    modern = PcbBuilder.create()
    assert modern.ensure_net("GND").name == "GND"
    assert modern.model.net == []


def _collect_identifiers(value: Any) -> list[str]:
    identifiers: list[str] = []
    if isinstance(value, BaseModel):
        extras = value.model_extra or {}
        for field_name in ("uuid", "tstamp"):
            if field_name in type(value).model_fields:
                identifier = getattr(value, field_name)
                if identifier is not None:
                    identifiers.append(str(identifier))
            if field_name in extras and extras[field_name] is not None:
                identifiers.append(str(extras[field_name]))
        for field_name in type(value).model_fields:
            if field_name not in {"uuid", "tstamp"}:
                identifiers.extend(_collect_identifiers(getattr(value, field_name)))
        for field_name, child in extras.items():
            if field_name not in {"uuid", "tstamp"}:
                identifiers.extend(_collect_identifiers(child))
    elif isinstance(value, dict):
        for field_name, child in value.items():
            if field_name in {"uuid", "tstamp"} and child is not None:
                identifiers.append(str(child))
            else:
                identifiers.extend(_collect_identifiers(child))
    elif isinstance(value, list):
        for child in value:
            identifiers.extend(_collect_identifiers(child))
    return identifiers


def _write_footprint_template(path: Path) -> None:
    path.write_text(
        """(footprint "Test:Reusable"
  (version 20240108)
  (generator "test")
  (layer "F.Cu")
  (uuid "00000000-0000-0000-0000-000000000001")
  (fp_text reference "REF**" (at 2 1 15) (layer "F.SilkS")
    (uuid "00000000-0000-0000-0000-000000000002"))
  (fp_line (start 1 0) (end 3 0) (stroke (width 0.12) (type default))
    (layer "F.SilkS") (uuid "00000000-0000-0000-0000-000000000003"))
  (pad "1" smd rect (at -1 0) (size 1 1)
    (layers "F.Cu" "F.Mask" "F.Paste")
    (uuid "00000000-0000-0000-0000-000000000004"))
  (pad "1" smd rect (at 1 0) (size 1 1)
    (layers "F.Cu" "F.Mask" "F.Paste")
    (uuid "00000000-0000-0000-0000-000000000005"))
  (pad "2" smd rect (at 0 2) (size 1 1)
    (layers "F.Cu" "F.Mask" "F.Paste")
    (uuid "00000000-0000-0000-0000-000000000006")))
""",
        encoding="utf-8",
    )


def test_add_footprint_file_places_reusable_unique_instances(tmp_path: Path) -> None:
    template_path = tmp_path / "Reusable.kicad_mod"
    _write_footprint_template(template_path)
    template = read_from_file(template_path).model
    assert isinstance(template, Footprint)
    template.pads[2].net = NetRef(name="STALE")
    original_state = template.model_dump(mode="python", by_alias=True)
    original_identifiers = set(_collect_identifiers(template))

    builder = PcbBuilder.create()
    front = builder.add_footprint_file(
        template_path,
        reference="U1",
        at=Position(x=10, y=20),
        pad_nets={"1": "GND", "2": "VCC"},
    )
    back = builder.add_footprint_template(
        template,
        reference="U2",
        at=Position(x=30, y=40, angle=90),
        side=BoardSide.BACK,
        pad_nets={"1": "GND"},
        reference_at=Position(x=3, y=4),
    )

    front_identifiers = set(_collect_identifiers(front))
    back_identifiers = set(_collect_identifiers(back))
    assert front_identifiers
    assert back_identifiers
    assert front_identifiers.isdisjoint(back_identifiers)
    assert front_identifiers.isdisjoint(original_identifiers)
    assert back_identifiers.isdisjoint(original_identifiers)
    assert template.model_dump(mode="python", by_alias=True) == original_state

    front_reference = FootprintBuilder(front).reference
    back_reference = FootprintBuilder(back).reference
    assert front_reference is not None and front_reference.value == "U1"
    assert [pad.net.name for pad in front.pads] == ["GND", "GND", "VCC"]  # type: ignore[union-attr]
    assert back.layer == "B.Cu"
    assert back_reference is not None
    assert back_reference.at == Position(x=-3, y=4)
    assert [pad.layers[0] for pad in back.pads] == ["B.Cu", "B.Cu", "B.Cu"]
    assert [pad.net.name if pad.net else None for pad in back.pads] == [
        "GND",
        "GND",
        None,
    ]

    reparsed = read_from_string(write_to_string(builder.build())).model
    assert isinstance(reparsed, Pcb)
    assert len(reparsed.footprint) == 2


def test_footprint_file_validates_pad_mappings_and_document_type(
    tmp_path: Path,
) -> None:
    template_path = tmp_path / "Reusable.kicad_mod"
    _write_footprint_template(template_path)
    builder = PcbBuilder.create(version=20240108)

    with pytest.raises(ValueError, match="Unknown footprint pad number.*99"):
        builder.add_footprint_file(
            template_path,
            reference="U1",
            at=Position(x=0, y=0),
            pad_nets={"99": "GND"},
        )
    assert builder.model.footprint == []
    assert builder.model.net == []

    with pytest.raises(FileNotFoundError):
        builder.add_footprint_file(
            tmp_path / "missing.kicad_mod",
            reference="U1",
            at=Position(x=0, y=0),
        )

    board_path = tmp_path / "not-a-footprint.kicad_pcb"
    board_path.write_text(
        '(kicad_pcb (version 20240108) (generator "test"))\n',
        encoding="utf-8",
    )
    with pytest.raises(TypeError, match="Expected a KiCad footprint document"):
        builder.add_footprint_file(
            board_path,
            reference="U1",
            at=Position(x=0, y=0),
        )

    placed = builder.add_footprint_file(
        template_path,
        reference="U1",
        at=Position(x=0, y=0),
        pad_nets={"1": "GND"},
    )
    assert placed.pads[0].net is not None
    assert placed.pads[0].net.code == 1


def test_instantiation_creates_a_default_reference_when_missing() -> None:
    template = Footprint(name="NoReference", layer="F.Cu")

    instance = FootprintBuilder(template).instantiate(
        reference="U1",
        at=Position(x=5, y=6),
        side=BoardSide.BACK,
    )

    assert instance.reference is not None
    assert instance.reference.value == "U1"
    assert instance.reference.at == Position(x=0, y=0)
    assert instance.reference.layer == "B.SilkS"
    assert instance.reference.effects is not None
    assert instance.reference.effects.justify is not None
    assert instance.reference.effects.justify.mirror is True
