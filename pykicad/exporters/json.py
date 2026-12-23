from __future__ import annotations

import enum
import math
from dataclasses import dataclass, replace
from typing import Any

from pydantic import BaseModel

from ..document import KicadDocument
from ..models import design_rules as design_rules_types
from ..models import netlist as netlist_types
from ..models import pcb as pcb_types
from ..models import schematic as schematic_types
from ..parser.declarative import DocumentModel


DOCUMENT_SCHEMA = "pykicad.document"
INSPECT_SCHEMA = "pykicad.inspect"
SCHEMA_VERSION = 1


_GLOBAL_FIELD_RENAMES = {
    "at": "position",
    "class_name": "class",
    "lib_id": "library_id",
    "refdes": "reference",
    "tstamp": "timestamp",
}

_MODEL_FIELD_RENAMES: dict[type[BaseModel], dict[str, str]] = {
    pcb_types.Pcb: {
        "property": "properties",
        "net": "nets",
        "footprint": "footprints",
        "graphic_item": "graphics",
        "track": "tracks",
        "zone": "zones",
        "group": "groups",
    },
    pcb_types.Footprint: {
        "property": "properties",
        "fp_text": "texts",
        "fp_line": "lines",
        "fp_rect": "rectangles",
        "fp_arc": "arcs",
        "fp_circle": "circles",
        "fp_poly": "polygons",
    },
    schematic_types.Schematic: {
        "lib_symbols": "library_symbols",
        "polyline": "polylines",
        "text": "texts",
    },
    netlist_types.Netlist: {"libparts": "library_parts"},
    netlist_types.Component: {"property": "properties"},
}


@dataclass(frozen=True)
class _ExportContext:
    pcb: pcb_types.Pcb | None = None
    footprint: pcb_types.Footprint | None = None
    net_by_code: dict[int, pcb_types.Net] | None = None
    net_by_name: dict[str, pcb_types.Net] | None = None


def _document_model(document: DocumentModel | KicadDocument[Any]) -> DocumentModel:
    return document.model if isinstance(document, KicadDocument) else document


def _document_type(document: DocumentModel) -> str:
    if isinstance(document, pcb_types.Pcb):
        return "pcb"
    if isinstance(document, pcb_types.Footprint):
        return "footprint"
    if isinstance(document, schematic_types.Schematic):
        return "schematic"
    if isinstance(document, netlist_types.Netlist):
        return "netlist"
    if isinstance(document, design_rules_types.DesignRules):
        return "design_rules"
    raise TypeError(f"Unsupported document model {type(document).__name__!r}.")


def _field_name(model: BaseModel, field_name: str) -> str:
    model_names = _MODEL_FIELD_RENAMES.get(type(model), {})
    return model_names.get(field_name, _GLOBAL_FIELD_RENAMES.get(field_name, field_name))


def _serialize_mapping(value: dict[Any, Any], context: _ExportContext) -> dict[str, Any]:
    result: dict[str, Any] = {}

    arguments: list[Any] = []
    if "_required" in value:
        arguments.append(_serialize_value(value["_required"], context))
    if "_requireds" in value:
        requireds = value["_requireds"]
        if isinstance(requireds, list):
            arguments.extend(_serialize_value(item, context) for item in requireds)
        else:
            arguments.append(_serialize_value(requireds, context))
    if arguments:
        result["arguments"] = arguments

    if "_items" in value:
        result["items"] = _serialize_value(value["_items"], context)

    for key, item in value.items():
        if key in {"_required", "_requireds", "_items"} or item is None:
            continue
        result[str(key)] = _serialize_value(item, context)
    return result


def _serialize_value(value: Any, context: _ExportContext) -> Any:
    if isinstance(value, BaseModel):
        return _serialize_model(value, context)
    if isinstance(value, enum.Enum):
        return _serialize_value(value.value, context)
    if isinstance(value, dict):
        return _serialize_mapping(value, context)
    if isinstance(value, set):
        return [_serialize_value(item, context) for item in sorted(value, key=repr)]
    if isinstance(value, (list, tuple)):
        return [_serialize_value(item, context) for item in value]
    return value


def _context_for_pcb(board: pcb_types.Pcb) -> _ExportContext:
    net_by_code = {net.code: net for net in board.net if net.code is not None}
    net_by_name = {net.name: net for net in board.net}
    return _ExportContext(
        pcb=board,
        net_by_code=net_by_code,
        net_by_name=net_by_name,
    )


def _property_value(properties: list[Any], name: str) -> str | None:
    expected = name.casefold()
    for prop in properties:
        if prop.name.casefold() == expected:
            return prop.value
    return None


def _footprint_text_value(footprint: pcb_types.Footprint, name: str) -> str | None:
    value = _property_value(footprint.fp_text, name)
    if value is not None:
        return value
    return _property_value(footprint.property, name)


def _position_data(position: Any) -> dict[str, float] | None:
    if position is None:
        return None
    return {
        "x": float(position.x),
        "y": float(position.y),
        "angle": float(getattr(position, "angle", 0.0)),
    }


def _absolute_pad_position(
    footprint_position: Any,
    pad_position: Any,
) -> dict[str, float] | None:
    footprint = _position_data(footprint_position)
    pad = _position_data(pad_position)
    if footprint is None and pad is None:
        return None
    if footprint is None:
        return pad
    if pad is None:
        return footprint

    angle_radians = math.radians(footprint["angle"])
    cos_angle = math.cos(angle_radians)
    sin_angle = math.sin(angle_radians)
    return {
        "x": footprint["x"] + pad["x"] * cos_angle - pad["y"] * sin_angle,
        "y": footprint["y"] + pad["x"] * sin_angle + pad["y"] * cos_angle,
        "angle": footprint["angle"] + pad["angle"],
    }


def _normalized_net(value: Any, name: str | None, context: _ExportContext) -> dict[str, Any] | None:
    code: int | None = None
    net_name = name

    if isinstance(value, pcb_types.NetRef):
        code = value.code
        net_name = value.name or net_name
    elif isinstance(value, int):
        code = value
    elif isinstance(value, str):
        net_name = value

    if code is not None and context.net_by_code:
        declared = context.net_by_code.get(code)
        if declared is not None:
            net_name = net_name or declared.name
    if net_name is not None and context.net_by_name:
        declared = context.net_by_name.get(net_name)
        if declared is not None:
            code = code if code is not None else declared.code

    result: dict[str, Any] = {}
    if code is not None:
        result["code"] = code
    if net_name is not None:
        result["name"] = net_name
    return result or None


def _enrich_model(model: BaseModel, data: dict[str, Any], context: _ExportContext) -> None:
    if isinstance(model, pcb_types.Footprint):
        reference = _footprint_text_value(model, "reference")
        value = _footprint_text_value(model, "value")
        if reference is not None:
            data["reference"] = reference
        if value is not None:
            data["value"] = value

    if isinstance(model, pcb_types.Pad):
        if context.pcb is not None:
            footprint_position = (
                context.footprint.at if context.footprint is not None else None
            )
            absolute = _absolute_pad_position(footprint_position, model.at)
            if absolute is not None:
                data["absolute_position"] = absolute

    if isinstance(
        model,
        (pcb_types.Pad, pcb_types.Segment, pcb_types.TrackVia, pcb_types.Arc),
    ):
        net = _normalized_net(model.net, None, context)
        if net is None:
            data.pop("net", None)
        else:
            data["net"] = net

    if isinstance(model, pcb_types.Zone):
        net = _normalized_net(model.net, model.net_name, context)
        data.pop("net_name", None)
        if net is None:
            data.pop("net", None)
        else:
            data["net"] = net

    if isinstance(model, schematic_types.SchematicSymbol):
        reference = _property_value(model.properties, "reference")
        value = model.value or _property_value(model.properties, "value")
        footprint = model.footprint or _property_value(model.properties, "footprint")
        if reference is not None:
            data["reference"] = reference
        if value is not None:
            data["value"] = value
        if footprint is not None:
            data["footprint"] = footprint


def _serialize_model(model: BaseModel, context: _ExportContext) -> dict[str, Any]:
    if isinstance(model, pcb_types.Pcb):
        context = _context_for_pcb(model)
    elif isinstance(model, pcb_types.Footprint):
        context = replace(context, footprint=model)

    result: dict[str, Any] = {}
    for field_name in type(model).model_fields:
        value = getattr(model, field_name)
        if value is None:
            continue
        if (
            isinstance(model, netlist_types.Netlist)
            and field_name == "libraries"
            and not isinstance(value, list)
        ):
            value = [value]
        result[_field_name(model, field_name)] = _serialize_value(value, context)

    extras = model.model_extra or {}
    if extras:
        result["extensions"] = _serialize_mapping(extras, context)

    _enrich_model(model, result, context)
    return result


def export_json_data(
    document: DocumentModel | KicadDocument[Any],
) -> dict[str, Any]:
    """Return an agent-friendly, versioned JSON representation of a KiCad document."""
    model = _document_model(document)
    return {
        "schema": DOCUMENT_SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "document_type": _document_type(model),
        "document": _serialize_model(model, _ExportContext()),
    }


def inspect_document(
    document: DocumentModel | KicadDocument[Any],
) -> dict[str, Any]:
    """Return a compact, versioned inventory of a parsed KiCad document."""
    model = _document_model(document)
    summary: dict[str, Any]

    if isinstance(model, pcb_types.Pcb):
        summary = {
            "version": model.version,
            "generator": model.generator,
            "counts": {
                "layers": len(model.layers),
                "nets": len(model.net),
                "footprints": len(model.footprint),
                "pads": sum(len(footprint.pads) for footprint in model.footprint),
                "graphics": len(model.graphic_item),
                "tracks": len(model.track),
                "segments": sum(isinstance(item, pcb_types.Segment) for item in model.track),
                "vias": sum(isinstance(item, pcb_types.TrackVia) for item in model.track),
                "arcs": sum(isinstance(item, pcb_types.Arc) for item in model.track),
                "zones": len(model.zone),
                "groups": len(model.group),
            },
        }
        if model.generator_version is not None:
            summary["generator_version"] = model.generator_version
    elif isinstance(model, pcb_types.Footprint):
        summary = {
            "name": model.name,
            "counts": {
                "properties": len(model.property),
                "texts": len(model.fp_text),
                "graphics": sum(
                    len(items)
                    for items in (
                        model.fp_line,
                        model.fp_rect,
                        model.fp_arc,
                        model.fp_circle,
                        model.fp_poly,
                    )
                ),
                "pads": len(model.pads),
            },
        }
        if model.layer is not None:
            summary["layer"] = model.layer
    elif isinstance(model, schematic_types.Schematic):
        summary = {
            "version": model.version,
            "generator": model.generator,
            "counts": {
                "library_symbols": len(model.lib_symbols),
                "symbols": len(model.symbols),
                "wires": len(model.wires),
                "junctions": len(model.junctions),
                "polylines": len(model.polyline),
                "texts": len(model.text),
                "labels": len(model.labels),
                "global_labels": len(model.global_labels),
                "hierarchical_labels": len(model.hierarchical_labels),
            },
        }
        if model.generator_version is not None:
            summary["generator_version"] = model.generator_version
    elif isinstance(model, netlist_types.Netlist):
        libraries = (
            model.libraries if isinstance(model.libraries, list) else [model.libraries]
        )
        summary = {
            "version": model.version,
            "counts": {
                "components": len(model.components),
                "library_parts": len(model.libparts),
                "libraries": len(libraries),
                "nets": len(model.nets),
                "nodes": sum(len(net.nodes) for net in model.nets),
            },
        }
    elif isinstance(model, design_rules_types.DesignRules):
        summary = {
            "counts": {
                "rules": len(model.rules),
                "constraints": sum(len(rule.constraints) for rule in model.rules),
            },
        }
        if model.version is not None:
            summary["version"] = model.version
    else:
        _document_type(model)
        raise AssertionError("unreachable")

    return {
        "schema": INSPECT_SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "document_type": _document_type(model),
        "summary": summary,
    }
