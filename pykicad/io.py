"""High-level KiCad document loading and writing."""

from __future__ import annotations

from pathlib import Path
from typing import TypeAlias

from pykicad.document import KicadDocument
from pykicad.models.pcb import Footprint, Pcb
from pykicad.parser.declarative import DocumentModel, parse_document
from pykicad.writer.pcb import serialize_document


WritableModel: TypeAlias = Pcb | Footprint
WritableDocument: TypeAlias = KicadDocument[Pcb] | KicadDocument[Footprint]
Writable: TypeAlias = WritableModel | WritableDocument


def read_from_string(content: str) -> KicadDocument[DocumentModel]:
    """Parse source text and retain it separately from the resulting model."""

    return KicadDocument(model=parse_document(content), source=content)


def read_from_file(file_path: str | Path) -> KicadDocument[DocumentModel]:
    """Read a KiCad document without normalizing its line endings."""

    with Path(file_path).open("r", encoding="utf-8", newline="") as input_file:
        return read_from_string(input_file.read())


def write_to_string(document: Writable) -> str:
    """Serialize a writable model or parsed document to KiCad source text."""

    if isinstance(document, KicadDocument):
        model = document.model
        if not isinstance(model, (Pcb, Footprint)):
            raise ValueError(
                "Writing is currently only supported for PCB and footprint documents."
            )
        original = parse_document(document.source)
        if not isinstance(original, (Pcb, Footprint)):
            raise ValueError(
                "Writing is currently only supported for PCB and footprint documents."
            )
        return serialize_document(model, source=document.source, original=original)
    else:
        model = document

    if not isinstance(model, (Pcb, Footprint)):
        raise ValueError(
            "Writing is currently only supported for PCB and footprint documents."
        )
    return serialize_document(model)


def write_to_file(document: Writable, file_path: str | Path) -> Path:
    """Write a PCB or footprint document without newline translation."""

    output_path = Path(file_path)
    with output_path.open("w", encoding="utf-8", newline="") as output_file:
        output_file.write(write_to_string(document))
    return output_path
