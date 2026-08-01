from pathlib import Path

from pykicad.models.netlist import Netlist
from pykicad.models.pcb import Pcb
from pykicad.models.schematic import Schematic
from pykicad.io import read_from_file, read_from_string, write_to_file


NETLIST_TEXT = """
(export
  (version "D")
  (design
    (source "demo.kicad_sch")
    (date "2026-04-11")
    (tool "eeschema")
    (sheet
      (number "1")
      (name "/")
      (tstamps "/")
      (title_block
        (title "Demo")
      )
    )
  )
  (components
    (comp
      (ref "R1")
      (value "10k")
      (footprint "Resistor_SMD:R_0603_1608Metric")
      (datasheet "")
      (fields
        (field "MPN" "ABC-123")
      )
      (libsource
        (lib "Device")
        (part "R")
        (description "Resistor")
      )
      (sheetpath
        (names "/")
        (tstamps "/")
      )
    )
  )
  (libparts
    (libpart
      (lib "Device")
      (part "R")
      (description "Resistor")
      (docs "~")
      (footprints
        (fp "Resistor_SMD:R_0603_1608Metric")
      )
      (fields
        (field "Value" "R")
      )
      (pins
        (pin "1" "A" "passive")
        (pin "2" "B" "passive")
      )
    )
  )
  (libraries
    (library
      (logical "Device")
      (uri "/tmp/device.lib")
    )
  )
  (nets
    (net "1" "Net-(R1-Pad1)"
      (class "Default")
      (node "R1" "1"
        (pinfunction "A")
        (pintype "passive")
      )
    )
  )
)
""".strip()


UNKNOWN_PCB_TEXT = """
(kicad_pcb
  (version 20240101)
  (generator "pcbnew")
  (mystery_root
    (flag yes)
  )
  (footprint "Test:Part"
    (layer "F.Cu")
    (mystery_fp
      (enabled yes)
    )
  )
)
""".strip()


SINGLE_LAYER_PAD_PCB_TEXT = """
(kicad_pcb
  (version 20260206)
  (generator "pcbnew")
  (footprint "Test:PasteOnly"
    (layer "F.Cu")
    (pad "" smd roundrect
      (at 0 0)
      (size 1 1)
      (layers "F.Paste")
    )
  )
)
""".strip()


def test_declarative_parser_reads_sample_board_fixture() -> None:
    pcb = read_from_file("testdata/STM32F4_REV2.kicad_pcb").model

    assert isinstance(pcb, Pcb)
    assert len(pcb.footprint) == 54
    assert len(pcb.graphic_item) == 35
    assert len(pcb.track) == 312
    assert any(len(footprint.pads) == 64 for footprint in pcb.footprint)


def test_declarative_parser_reads_sample_schematic_fixture() -> None:
    schematic = read_from_file("testdata/sample.kicad_sch").model

    assert isinstance(schematic, Schematic)
    assert len(schematic.symbols) == 2
    assert len(schematic.wires) == 2
    assert len(schematic.labels) == 2


def test_declarative_parser_reads_inline_netlist() -> None:
    netlist = read_from_string(NETLIST_TEXT).model

    assert isinstance(netlist, Netlist)
    assert netlist.components[0].fields["MPN"] == "ABC-123"
    assert netlist.libparts[0].footprints == ["Resistor_SMD:R_0603_1608Metric"]
    assert netlist.nets[0].class_name == "Default"
    assert netlist.nets[0].nodes[0].pinfunction == "A"


def test_declarative_parser_keeps_unknown_tags() -> None:
    pcb = read_from_string(UNKNOWN_PCB_TEXT).model

    assert isinstance(pcb, Pcb)
    assert getattr(pcb, "mystery_root") == {"flag": "yes"}
    assert getattr(pcb.footprint[0], "mystery_fp") == {"enabled": "yes"}


def test_declarative_parser_wraps_single_value_collection_nodes() -> None:
    pcb = read_from_string(SINGLE_LAYER_PAD_PCB_TEXT).model

    assert isinstance(pcb, Pcb)
    assert pcb.footprint[0].pads[0].layers == ["F.Paste"]


def test_declarative_parser_round_trips_sample_board_without_changes(tmp_path) -> None:
    source_path = Path("testdata/STM32F4_REV2.kicad_pcb")
    original_text = source_path.read_text(encoding="utf-8")

    pcb = read_from_file(source_path)
    output_path = tmp_path / "STM32F4_REV2-roundtrip.kicad_pcb"

    written_path = write_to_file(pcb, output_path)

    assert written_path.read_text(encoding="utf-8") == original_text
