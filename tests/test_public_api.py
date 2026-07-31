from __future__ import annotations

import pykicad
from pykicad.models.netlist import Netlist
from pykicad.models.pcb import Pcb
from pykicad.models.schematic import Schematic


def test_root_package_exports_document_models_and_parser() -> None:
    assert pykicad.Pcb is Pcb
    assert pykicad.Schematic is Schematic
    assert pykicad.Netlist is Netlist

    document = pykicad.read_from_string(
        "(kicad_pcb (version 20240101) (generator pcbnew))"
    )

    assert isinstance(document, Pcb)
    assert document.version == 20240101
    assert pykicad.__version__


def test_svg_api_is_not_part_of_the_pcb_model() -> None:
    assert not hasattr(Pcb, "to_svg")
    assert not hasattr(Pcb, "write_svg")
