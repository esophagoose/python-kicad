from __future__ import annotations

import argparse
import fnmatch
import json
import math
from pathlib import Path
from typing import Any

from pykicad.models.pcb import Footprint, Pad, Pcb
from pykicad.parser.declarative import read_from_file


PAD_TYPE_CHOICES = ("smd", "thru_hole", "connect", "np_thru_hole")


def _position_data(position: Any) -> dict[str, float] | None:
    if position is None:
        return None
    return {
        "x": float(position.x),
        "y": float(position.y),
        "angle": float(getattr(position, "angle", 0.0)),
    }


def _properties_map(footprint: Footprint) -> dict[str, str]:
    result: dict[str, str] = {}
    for prop in footprint.property:
        result[prop.name] = prop.value
    return result


def _fp_text_value(footprint: Footprint, name: str) -> str | None:
    for text in footprint.fp_text:
        if text.name.lower() == name.lower():
            return text.value
    for prop in footprint.property:
        if prop.name.lower() == name.lower():
            return prop.value
    return None


def _footprint_reference(footprint: Footprint) -> str | None:
    return _fp_text_value(footprint, "reference")


def _footprint_value(footprint: Footprint) -> str | None:
    return _fp_text_value(footprint, "value")


def _matches_any(value: str | None, patterns: list[str]) -> bool:
    if not patterns:
        return True
    if value is None:
        return False
    return any(fnmatch.fnmatchcase(value, pattern) for pattern in patterns)


def _matches_layer(values: list[str], patterns: list[str]) -> bool:
    if not patterns:
        return True
    return any(_matches_any(value, patterns) for value in values)


def _parse_property_filter(value: str) -> tuple[str, str]:
    if "=" not in value:
        raise argparse.ArgumentTypeError(
            f"Invalid property filter {value!r}. Expected NAME=VALUE."
        )
    name, expected = value.split("=", 1)
    if not name:
        raise argparse.ArgumentTypeError("Property filter name cannot be empty.")
    return name, expected


def _property_filters_match(
    properties: dict[str, str], property_filters: list[tuple[str, str]]
) -> bool:
    for name, pattern in property_filters:
        actual = properties.get(name)
        if actual is None or not fnmatch.fnmatchcase(actual, pattern):
            return False
    return True


def _absolute_pad_position(
    footprint_position: dict[str, float] | None,
    pad_position: dict[str, float] | None,
) -> dict[str, float] | None:
    if footprint_position is None and pad_position is None:
        return None
    if footprint_position is None:
        return pad_position
    if pad_position is None:
        return footprint_position

    angle_radians = math.radians(footprint_position["angle"])
    cos_angle = math.cos(angle_radians)
    sin_angle = math.sin(angle_radians)
    x = footprint_position["x"] + pad_position["x"] * cos_angle - pad_position["y"] * sin_angle
    y = footprint_position["y"] + pad_position["x"] * sin_angle + pad_position["y"] * cos_angle
    return {
        "x": x,
        "y": y,
        "angle": footprint_position["angle"] + pad_position["angle"],
    }


def footprint_records(board: Pcb) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for footprint in board.footprint:
        properties = _properties_map(footprint)
        records.append(
            {
                "reference": _footprint_reference(footprint),
                "value": _footprint_value(footprint),
                "name": footprint.name,
                "layer": footprint.layer,
                "position": _position_data(footprint.at),
                "properties": properties,
            }
        )
    return records


def pad_records(board: Pcb) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for footprint in board.footprint:
        footprint_position = _position_data(footprint.at)
        footprint_reference = _footprint_reference(footprint)
        footprint_value = _footprint_value(footprint)
        for pad in footprint.pads:
            pad_position = _position_data(pad.at)
            net_name = pad.net.name if pad.net is not None else None
            net_code = pad.net.code if pad.net is not None else None
            records.append(
                {
                    "footprint_reference": footprint_reference,
                    "footprint_value": footprint_value,
                    "footprint_name": footprint.name,
                    "footprint_layer": footprint.layer,
                    "number": pad.number,
                    "pad_type": pad.pad_type,
                    "shape": pad.shape,
                    "layers": list(pad.layers),
                    "net": {"code": net_code, "name": net_name} if pad.net is not None else None,
                    "position": pad_position,
                    "absolute_position": _absolute_pad_position(
                        footprint_position=footprint_position,
                        pad_position=pad_position,
                    ),
                }
            )
    return records


def filter_footprints(
    board: Pcb,
    *,
    references: list[str],
    names: list[str],
    layers: list[str],
    values: list[str],
    property_filters: list[tuple[str, str]],
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for record in footprint_records(board):
        if not _matches_any(record["reference"], references):
            continue
        if not _matches_any(record["name"], names):
            continue
        if not _matches_any(record["value"], values):
            continue
        if not _matches_layer([record["layer"]] if record["layer"] else [], layers):
            continue
        if not _property_filters_match(record["properties"], property_filters):
            continue
        results.append(record)
    return results


def filter_pads(
    board: Pcb,
    *,
    references: list[str],
    names: list[str],
    layers: list[str],
    pad_numbers: list[str],
    pad_types: list[str],
    pad_shapes: list[str],
    nets: list[str],
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for record in pad_records(board):
        if not _matches_any(record["footprint_reference"], references):
            continue
        if not _matches_any(record["footprint_name"], names):
            continue
        if not _matches_layer(record["layers"], layers):
            continue
        if not _matches_any(record["number"], pad_numbers):
            continue
        if not _matches_any(record["pad_type"], pad_types):
            continue
        if not _matches_any(record["shape"], pad_shapes):
            continue
        net_name = None if record["net"] is None else record["net"]["name"]
        if not _matches_any(net_name, nets):
            continue
        results.append(record)
    return results


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Filter footprints or pads from a KiCad .kicad_pcb file and emit JSON."
    )
    parser.add_argument("board", help="Path to the .kicad_pcb file.")
    parser.add_argument(
        "kind",
        choices=("footprints", "pads"),
        help="Record type to emit.",
    )
    parser.add_argument(
        "--reference",
        action="append",
        default=[],
        help="Glob pattern for footprint reference, for example R* or U1.",
    )
    parser.add_argument(
        "--footprint",
        action="append",
        default=[],
        help="Glob pattern for footprint name, for example Resistor_*:*0603*.",
    )
    parser.add_argument(
        "--layer",
        action="append",
        default=[],
        help="Glob pattern for layer names. Matches footprint layer or pad layers.",
    )
    parser.add_argument(
        "--value",
        action="append",
        default=[],
        help="Glob pattern for footprint value. Only applies to footprint queries.",
    )
    parser.add_argument(
        "--property",
        dest="property_filters",
        action="append",
        type=_parse_property_filter,
        default=[],
        help="Footprint property filter in NAME=VALUE form. VALUE supports glob matching.",
    )
    parser.add_argument(
        "--pad-number",
        action="append",
        default=[],
        help="Glob pattern for pad numbers. Only applies to pad queries.",
    )
    parser.add_argument(
        "--pad-type",
        action="append",
        choices=PAD_TYPE_CHOICES,
        default=[],
        help="Pad type filter. Choices: smd, thru_hole, connect, np_thru_hole.",
    )
    parser.add_argument(
        "--pad-shape",
        action="append",
        default=[],
        help="Glob pattern for pad shapes such as rect or oval.",
    )
    parser.add_argument(
        "--net",
        action="append",
        default=[],
        help="Glob pattern for pad net names. Only applies to pad queries.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    board = read_from_file(args.board)
    if not isinstance(board, Pcb):
        raise ValueError("Expected a KiCad PCB document.")
    if args.kind == "footprints":
        records = filter_footprints(
            board,
            references=args.reference,
            names=args.footprint,
            layers=args.layer,
            values=args.value,
            property_filters=args.property_filters,
        )
    else:
        records = filter_pads(
            board,
            references=args.reference,
            names=args.footprint,
            layers=args.layer,
            pad_numbers=args.pad_number,
            pad_types=args.pad_type,
            pad_shapes=args.pad_shape,
            nets=args.net,
        )

    print(json.dumps(records, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
