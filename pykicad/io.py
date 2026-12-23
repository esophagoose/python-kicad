"""High-level KiCad document loading and writing."""

from __future__ import annotations

from pathlib import Path
from typing import TypeAlias

from pykicad.document import KicadDocument
from pykicad.models.design_rules import DesignRules
from pykicad.models.pcb import Footprint, Pcb
from pykicad.parser.declarative import DocumentModel, parse_document
from pykicad.parser.design_rules import parse_design_rules
from pykicad.writer.design_rules import serialize_design_rules
from pykicad.writer.pcb import serialize_document


WritableModel: TypeAlias = Pcb | Footprint | DesignRules
WritableDocument: TypeAlias = (
    KicadDocument[Pcb] | KicadDocument[Footprint] | KicadDocument[DesignRules]
)
Writable: TypeAlias = WritableModel | WritableDocument

_UNSUPPORTED_WRITE = (
    "Writing is currently only supported for PCB, footprint, and design rule documents."
)


def read_from_string(content: str) -> KicadDocument[DocumentModel]:
    """Parse source text and retain it separately from the resulting model."""

    return KicadDocument(model=parse_document(content), source=content)


def read_from_file(file_path: str | Path) -> KicadDocument[DocumentModel]:
    """Read a KiCad document without normalizing its line endings.

    A ``.kicad_dru`` file is always read as design rules, including an empty
    or comment-only file that content alone cannot identify.
    """

    path = Path(file_path)
    with path.open("r", encoding="utf-8", newline="") as input_file:
        content = input_file.read()
    if path.suffix.lower() == ".kicad_dru":
        return KicadDocument(model=parse_design_rules(content), source=content)
    return read_from_string(content)


def write_to_string(document: Writable) -> str:
    """Serialize a writable model or parsed document to KiCad source text."""

    if isinstance(document, KicadDocument):
        model = document.model
        if isinstance(model, DesignRules):
            return serialize_design_rules(model, source=document.source)
        if not isinstance(model, (Pcb, Footprint)):
            raise ValueError(_UNSUPPORTED_WRITE)
        original = parse_document(document.source)
        if not isinstance(original, (Pcb, Footprint)):
            raise ValueError(_UNSUPPORTED_WRITE)
        return serialize_document(model, source=document.source, original=original)
    else:
        model = document

    if isinstance(model, DesignRules):
        return serialize_design_rules(model)
    if not isinstance(model, (Pcb, Footprint)):
        raise ValueError(_UNSUPPORTED_WRITE)
    return serialize_document(model)


def write_to_file(document: Writable, file_path: str | Path) -> Path:
    """Write a writable document without newline translation."""

    output_path = Path(file_path)
    with output_path.open("w", encoding="utf-8", newline="") as output_file:
        output_file.write(write_to_string(document))
    return output_path
