from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from pykicad.models.pcb import Pcb
from pykicad.parser.declarative import read_from_file


JLCPCB_PART_NUMBER_FIELDS = (
    "jlcpcb part #",
    "jlcpcb part number",
    "lcsc",
    "lcsc part #",
    "lcsc part number",
)

COMMENT_FIELDS = (
    "comment",
    "description",
    "value",
)


@dataclass(frozen=True)
class JlcpcbPlacementRow:
    designator: str
    mid_x: float
    mid_y: float
    layer: str
    rotation: float


@dataclass(frozen=True)
class JlcpcbBomRow:
    comment: str
    designators: Tuple[str, ...]
    footprint: str
    part_number: str


@dataclass(frozen=True)
class NormalizedFootprint:
    name: str
    layer: Optional[str]
    at: Optional[Tuple[float, float, float]]
    properties: Dict[str, str]
    reference: Optional[str]
    value: Optional[str]
    exclude_from_bom: bool
    exclude_from_pos: bool


def _normalized_key(value: str) -> str:
    return " ".join(value.strip().lower().split())


def _first_present(properties: Dict[str, str], keys: Sequence[str]) -> Optional[str]:
    for key in keys:
        value = properties.get(key)
        if value:
            return value
    return None


def _footprint_name(footprint: NormalizedFootprint) -> str:
    properties = footprint.properties
    explicit = properties.get("footprint")
    if explicit:
        return explicit
    return footprint.name.split(":")[-1]


def _part_number(properties: Dict[str, str]) -> Optional[str]:
    return _first_present(properties, JLCPCB_PART_NUMBER_FIELDS)


def _is_true(value: object) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return _normalized_key(value) in {"yes", "true", "1"}
    return False


def _is_false(value: object) -> bool:
    if isinstance(value, bool):
        return not value
    if isinstance(value, str):
        return _normalized_key(value) in {"no", "false", "0"}
    return False


def _is_dnp(properties: Dict[str, str]) -> bool:
    if _is_true(properties.get("dnp")):
        return True
    populate = properties.get("populate")
    if populate is not None and _is_false(populate):
        return True
    return False


def _side(layer: Optional[str]) -> Optional[str]:
    if not layer:
        return None
    if layer.startswith("F."):
        return "top"
    if layer.startswith("B."):
        return "bottom"
    return None


def _designator_sort_key(value: str) -> Tuple[str, int, str]:
    prefix = []
    digits = []
    for char in value:
        if char.isdigit():
            digits.append(char)
        elif digits:
            break
        else:
            prefix.append(char)
    suffix = value[len(prefix) + len(digits) :]
    return ("".join(prefix), int("".join(digits) or "0"), suffix)


def _format_number(value: float) -> str:
    text = f"{value:.6f}".rstrip("0").rstrip(".")
    return text or "0"


def _normalize_at(value: Any) -> Optional[Tuple[float, float, float]]:
    if isinstance(value, list) and len(value) >= 2:
        angle = float(value[2]) if len(value) > 2 else 0.0
        return (float(value[0]), float(value[1]), angle)
    if value is not None and hasattr(value, "x") and hasattr(value, "y"):
        angle = float(getattr(value, "angle", 0.0))
        return (float(value.x), float(value.y), angle)
    return None


def _normalize_model_footprint(footprint: Any) -> NormalizedFootprint:
    properties = {
        _normalized_key(prop.name): prop.value.strip()
        for prop in getattr(footprint, "property", [])
        if getattr(prop, "name", None) and getattr(prop, "value", None) is not None
    }
    reference = properties.get("reference")
    value = properties.get("value")
    for text in getattr(footprint, "fp_text", []):
        text_name = _normalized_key(getattr(text, "name", ""))
        text_value = getattr(text, "value", "").strip()
        if text_name == "reference" and not reference and text_value:
            reference = text_value
        if text_name == "value" and not value and text_value:
            value = text_value

    return NormalizedFootprint(
        name=footprint.name,
        layer=getattr(footprint, "layer", None),
        at=_normalize_at(getattr(footprint, "at", None)),
        properties=properties,
        reference=reference,
        value=value,
        exclude_from_bom=_is_true(getattr(footprint, "exclude_from_bom", False))
        or _is_true(properties.get("exclude from bom")),
        exclude_from_pos=_is_true(getattr(footprint, "exclude_from_pos_files", False))
        or _is_true(properties.get("exclude from position files")),
    )


def _normalized_footprints(board: Pcb) -> List[NormalizedFootprint]:
    return [_normalize_model_footprint(footprint) for footprint in board.footprint]


def bom_rows_for_pcb(board: Pcb) -> List[JlcpcbBomRow]:
    grouped: Dict[Tuple[str, str, str], List[str]] = {}

    for footprint in _normalized_footprints(board):
        properties = footprint.properties
        if footprint.exclude_from_bom or _is_dnp(properties):
            continue

        reference = footprint.reference
        comment = _first_present(properties, COMMENT_FIELDS) or footprint.value
        part_number = _part_number(properties)
        if not reference or not comment or not part_number:
            continue

        key = (comment, _footprint_name(footprint), part_number)
        grouped.setdefault(key, []).append(reference)

    rows = [
        JlcpcbBomRow(
            comment=comment,
            designators=tuple(sorted(designators, key=_designator_sort_key)),
            footprint=footprint_name,
            part_number=part_number,
        )
        for (comment, footprint_name, part_number), designators in grouped.items()
    ]

    return sorted(rows, key=lambda row: (_designator_sort_key(row.designators[0]), row.comment))


def placement_rows_for_pcb(board: Pcb) -> List[JlcpcbPlacementRow]:
    rows: List[JlcpcbPlacementRow] = []

    for footprint in _normalized_footprints(board):
        properties = footprint.properties
        if footprint.exclude_from_pos or _is_dnp(properties):
            continue

        reference = footprint.reference
        side = _side(footprint.layer)
        if not reference or footprint.at is None or side is None:
            continue

        rows.append(
            JlcpcbPlacementRow(
                designator=reference,
                mid_x=footprint.at[0],
                mid_y=footprint.at[1],
                layer=side,
                rotation=footprint.at[2],
            )
        )

    return sorted(rows, key=lambda row: _designator_sort_key(row.designator))


def bom_csv_rows(board: Pcb) -> List[List[str]]:
    return [
        ["Comment", "Designator", "Footprint", "JLCPCB Part #"],
        *[
            [
                row.comment,
                ",".join(row.designators),
                row.footprint,
                row.part_number,
            ]
            for row in bom_rows_for_pcb(board)
        ],
    ]


def placement_csv_rows(board: Pcb) -> List[List[str]]:
    return [
        ["Designator", "Mid X", "Mid Y", "Layer", "Rotation"],
        *[
            [
                row.designator,
                _format_number(row.mid_x),
                _format_number(row.mid_y),
                row.layer,
                _format_number(row.rotation),
            ]
            for row in placement_rows_for_pcb(board)
        ],
    ]


def write_csv(path: str | Path, rows: Iterable[Sequence[str]]) -> Path:
    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerows(rows)
    return output_path


def export_jlcpcb(
    board_path: str | Path,
    *,
    bom_path: str | Path | None = None,
    cpl_path: str | Path | None = None,
    output_dir: str | Path | None = None,
) -> tuple[Path, Path]:
    board = Path(board_path)
    pcb = read_from_file(str(board))
    if not isinstance(pcb, Pcb):
        raise ValueError("Expected a KiCad PCB document.")

    if output_dir is not None:
        output_root = Path(output_dir)
        bom_path = bom_path or output_root / f"{board.stem} - BOM.csv"
        cpl_path = cpl_path or output_root / f"{board.stem} - CPL.csv"
    else:
        bom_path = Path(bom_path) if bom_path is not None else board.with_name(f"{board.stem} - BOM.csv")
        cpl_path = Path(cpl_path) if cpl_path is not None else board.with_name(f"{board.stem} - CPL.csv")

    written_bom = write_csv(bom_path, bom_csv_rows(pcb))
    written_cpl = write_csv(cpl_path, placement_csv_rows(pcb))
    return written_bom, written_cpl


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Export JLCPCB BOM and CPL CSVs from a KiCad .kicad_pcb file."
    )
    parser.add_argument("board", help="Path to the .kicad_pcb file.")
    parser.add_argument(
        "--output-dir",
        help="Directory for generated CSVs. Defaults to the board file directory.",
    )
    parser.add_argument(
        "--bom",
        help="Explicit BOM CSV output path. Overrides the default BOM path.",
    )
    parser.add_argument(
        "--cpl",
        help="Explicit CPL CSV output path. Overrides the default CPL path.",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()
    bom_path, cpl_path = export_jlcpcb(
        args.board,
        bom_path=args.bom,
        cpl_path=args.cpl,
        output_dir=args.output_dir,
    )
    print(f"Wrote JLCPCB BOM: {bom_path}")
    print(f"Wrote JLCPCB CPL: {cpl_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
