from __future__ import annotations

import csv
from dataclasses import dataclass
from io import StringIO
from pathlib import Path
from typing import List, Optional, Tuple

from pykicad.models.pcb import Footprint, Pcb


PASSIVE_REFERENCE_PREFIXES = {"R", "C", "L"}
PASSIVE_FOOTPRINT_PREFIXES = ("RES_", "CAP_", "L_")


def _designator_sort_key(value: str) -> Tuple[str, int, str]:
    prefix: List[str] = []
    digits: List[str] = []
    for char in value:
        if char.isdigit():
            digits.append(char)
        elif digits:
            break
        else:
            prefix.append(char)
    suffix = value[len(prefix) + len(digits) :]
    return ("".join(prefix), int("".join(digits) or "0"), suffix)


def _reference_prefix(value: str) -> str:
    prefix: List[str] = []
    for char in value:
        if char.isdigit():
            break
        prefix.append(char)
    return "".join(prefix).upper()


def _is_passive_footprint(footprint: Footprint, reference: str) -> bool:
    suffix = reference.rsplit("_", 1)[-1]
    if _reference_prefix(suffix) in PASSIVE_REFERENCE_PREFIXES:
        return True
    return footprint.name.upper().startswith(PASSIVE_FOOTPRINT_PREFIXES)


def property_value(footprint: Footprint, name: str) -> Optional[str]:
    for prop in footprint.property:
        if prop.name.lower() == name.lower():
            return prop.value
    return None


def fp_text_value(footprint: Footprint, name: str) -> Optional[str]:
    for text in footprint.fp_text:
        if text.name.lower() == name.lower():
            return text.value
    return None


def footprint_reference(footprint: Footprint) -> Optional[str]:
    return property_value(footprint, "Reference") or fp_text_value(footprint, "reference")


def bom_footprint(footprint: Footprint, reference: str) -> str:
    if _is_passive_footprint(footprint, reference):
        value = property_value(footprint, "Value")
        if value is not None:
            normalized = value.strip()
            if normalized:
                return normalized
    return footprint.name


def manufacturer_part_number(footprint: Footprint) -> Optional[str]:
    value = property_value(footprint, "MPN")
    if value is None:
        return None

    normalized = value.strip()
    if normalized:
        return normalized
    if footprint.name:
        return footprint.name
    return None


def manufacturer(footprint: Footprint) -> str:
    for name in ("Manufacturer", "MFR", "MFG"):
        value = property_value(footprint, name)
        if value is not None:
            normalized = value.strip()
            if normalized:
                return normalized
    return ""


@dataclass(frozen=True)
class BomRow:
    manufacturer: str
    manufacturer_part_number: str
    footprints: Tuple[str, ...]
    references: Tuple[str, ...]
    quantity: int


def bom_rows(board: Pcb) -> List[BomRow]:
    grouped: dict[tuple[str, str, str], dict[str, set[str] | List[str]]] = {}

    for footprint in board.footprint:
        if footprint.exclude_from_bom:
            continue

        reference = footprint_reference(footprint)
        if not reference:
            continue

        part_number = manufacturer_part_number(footprint)
        if part_number is None:
            continue

        manufacturer_name = manufacturer(footprint)
        footprint_name = bom_footprint(footprint, reference)
        key = (manufacturer_name, part_number, footprint_name)
        group = grouped.setdefault(
            key,
            {"footprints": set(), "references": []},
        )
        group["footprints"].add(footprint_name)
        group["references"].append(reference)

    rows = [
        BomRow(
            manufacturer=manufacturer_name,
            manufacturer_part_number=part_number,
            footprints=tuple(sorted(group["footprints"])),
            references=tuple(sorted(group["references"], key=_designator_sort_key)),
            quantity=len(group["references"]),
        )
        for (manufacturer_name, part_number, footprint_name), group in grouped.items()
    ]
    return sorted(
        rows,
        key=lambda row: (
            _designator_sort_key(row.references[0]),
            row.manufacturer,
            row.manufacturer_part_number,
        ),
    )


def bom_csv_rows(board: Pcb) -> List[List[str]]:
    return [
        ["Manufacturer", "Manufacturer Part Number", "Footprint", "References", "Quantity"],
        *[
            [
                row.manufacturer,
                row.manufacturer_part_number,
                ",".join(row.footprints),
                ",".join(row.references),
                str(row.quantity),
            ]
            for row in bom_rows(board)
        ],
    ]


def to_bom_csv(board: Pcb) -> str:
    buffer = StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerows(bom_csv_rows(board))
    return buffer.getvalue()


def write_bom_csv(
    board: Pcb,
    path: str | Path,
    *,
    encoding: str = "utf-8",
) -> Path:
    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(to_bom_csv(board), encoding=encoding)
    return output_path
