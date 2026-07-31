from __future__ import annotations

import pytest
from pydantic import ValidationError

from pykicad.models.pcb import Pcb
from pykicad.models.schematic import FillType, PinType, Schematic
from pykicad.parser.declarative import read_from_string


@pytest.mark.parametrize("pin_type", [member.value for member in PinType])
def test_released_pin_types_parse_without_generator_version(pin_type: str) -> None:
    document = read_from_string(
        f"""
        (kicad_sch
          (version 20211123)
          (generator eeschema)
          (uuid "00000000-0000-0000-0000-000000000001")
          (paper "A4")
          (lib_symbols
            (symbol "Test:Part"
              (symbol "Part_0_1"
                (pin {pin_type} line
                  (at 0 0 0)
                  (length 2.54)
                  (name "~")
                  (number "1")
                )
              )
            )
          )
        )
        """
    )

    assert isinstance(document, Schematic)
    assert document.generator_version is None
    assert document.lib_symbols[0].symbols[0].pins[0].type.value == pin_type


def test_kicad_10_colored_fill_parses() -> None:
    document = read_from_string(
        """
        (kicad_sch
          (version 20260306)
          (generator eeschema)
          (generator_version "10.0")
          (uuid "00000000-0000-0000-0000-000000000001")
          (paper "A4")
          (lib_symbols
            (symbol "Test:Part"
              (symbol "Part_0_1"
                (rectangle
                  (start 0 0)
                  (end 1 1)
                  (stroke (width 0) (type default))
                  (fill (type color) (color 255 245 97 1))
                )
              )
            )
          )
        )
        """
    )

    fill = document.lib_symbols[0].symbols[0].rectangle.fill
    assert fill.type is FillType.COLOR
    assert fill.color == (255, 245, 97, 1)


def test_empty_schematic_may_omit_uuid() -> None:
    document = read_from_string(
        """
        (kicad_sch
          (version 20211123)
          (generator eeschema)
          (paper "A4")
          (lib_symbols)
          (symbol_instances)
        )
        """
    )

    assert document.uuid is None


def test_board_variants_preserve_timestamp_and_flags() -> None:
    document = read_from_string(
        """
        (kicad_pcb
          (version 20241229)
          (generator pcbnew)
          (generator_version 9.0)
          (general)
          (paper "A4" portrait)
          (footprint "Test:Part"
            (layer "F.Cu")
            (tedit 5E68)
            (fp_text value "VALUE"
              (at 0 0)
              (layer "F.SilkS" knockout)
            )
          )
          (via
            (at 0 0)
            (size 1)
            (layers "F.Cu" "B.Cu")
            (zone_layer_connections "F.Cu" "B.Cu")
          )
          (group ""
            (uuid "00000000-0000-0000-0000-000000000002")
            (members "00000000-0000-0000-0000-000000000003")
          )
        )
        """
    )

    assert isinstance(document, Pcb)
    assert document.generator_version == "9.0"
    assert document.general is not None
    assert document.paper == ["A4", "portrait"]
    assert document.footprint[0].tedit == "5E68"
    assert document.footprint[0].fp_text[0].layer == "F.SilkS"
    assert document.footprint[0].fp_text[0].knockout is True
    assert document.track[0].zone_layer_connections == ["F.Cu", "B.Cu"]
    assert document.group[0].identifier == "00000000-0000-0000-0000-000000000002"


def test_kicad_6_combined_generator_and_multilayer_segment_parse() -> None:
    document = read_from_string(
        """
        (kicad_pcb
          (version 20211014)
          (generator pcbnew 6.0.0)
          (segment
            (start 0 0)
            (end 1 1)
            (width 0.25)
            (layers "F.Cu" "F.Mask")
            (net 0)
          )
        )
        """
    )

    assert document.generator == "pcbnew"
    assert document.generator_version == "6.0.0"
    assert document.track[0].layer == "F.Cu"
    assert document.track[0].layers == ["F.Cu", "F.Mask"]


def test_single_polyline_point_remains_a_point_list() -> None:
    document = read_from_string(
        """
        (kicad_sch
          (version 20230121)
          (generator eeschema)
          (paper "A4")
          (lib_symbols
            (symbol "Test:Part"
              (symbol "Part_0_1"
                (polyline
                  (pts (xy -3.81 0))
                  (stroke (width 0) (type default))
                )
              )
            )
          )
        )
        """
    )

    points = document.lib_symbols[0].symbols[0].polyline.points
    assert [(point.x, point.y) for point in points] == [(-3.81, 0)]


@pytest.mark.parametrize("identifier_tag", ["id", "uuid"])
def test_group_accepts_each_released_identifier(identifier_tag: str) -> None:
    document = read_from_string(
        f"""
        (kicad_pcb
          (version 20241229)
          (generator pcbnew)
          (group "group"
            ({identifier_tag} "00000000-0000-0000-0000-000000000002")
          )
        )
        """
    )

    assert document.group[0].identifier == "00000000-0000-0000-0000-000000000002"


def test_unknown_pin_type_remains_invalid() -> None:
    with pytest.raises(ValidationError, match="future_type"):
        read_from_string(
            """
            (kicad_sch
              (version 20260306)
              (generator eeschema)
              (uuid "00000000-0000-0000-0000-000000000001")
              (paper "A4")
              (lib_symbols
                (symbol "Test:Part"
                  (symbol "Part_0_1"
                    (pin future_type line
                      (at 0 0 0)
                      (length 2.54)
                      (name "~")
                      (number "1")
                    )
                  )
                )
              )
            )
            """
        )


def test_malformed_position_raises_validation_error_not_index_error() -> None:
    with pytest.raises(ValidationError):
        read_from_string(
            """
            (kicad_pcb
              (version 20241229)
              (generator pcbnew)
              (gr_text "bad" (at unlocked) (layer "F.SilkS"))
            )
            """
        )
