from __future__ import annotations

import pykicad
from pykicad.models.netlist import Netlist
from pykicad.models.pcb import Footprint, Pcb
from pykicad.models.schematic import Schematic


def test_root_package_exports_document_models_and_parser() -> None:
    assert pykicad.Pcb is Pcb
    assert pykicad.Schematic is Schematic
    assert pykicad.Netlist is Netlist

    document = pykicad.read_from_string(
        "(kicad_pcb (version 20240101) (generator pcbnew))"
    )

    assert isinstance(document, pykicad.KicadDocument)
    assert isinstance(document.model, Pcb)
    assert document.model.version == 20240101
    assert pykicad.PcbBuilder(document.model).model is document.model
    assert pykicad.export_json_data(document)["document_type"] == "pcb"
    assert pykicad.inspect_document(document)["document_type"] == "pcb"
    assert pykicad.__version__


def test_svg_api_is_not_part_of_the_pcb_model() -> None:
    assert not hasattr(Pcb, "to_svg")
    assert not hasattr(Pcb, "write_svg")


def test_models_do_not_own_document_io_or_authoring_tools() -> None:
    assert not hasattr(Pcb, "create_new")
    assert not hasattr(Pcb, "write_kicad")
    assert not hasattr(Pcb, "add_via")
    assert not hasattr(Footprint, "create")
    assert not hasattr(Footprint, "place")
    assert not hasattr(Footprint, "set_reference")
