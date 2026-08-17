"""Canonical KiCad PCB and footprint serialization."""

from __future__ import annotations

import enum
import math
from typing import Any

from pydantic import BaseModel

import pykicad.models.pcb as pcb_types
from pykicad.models.base import BaseListModel, Point
from pykicad.parser.declarative import MODEL_SPECS, ModelSpec
from pykicad.parser.sexp import SexpSymbol
from pykicad.writer.formatter import format_kicad_sexp
from pykicad.writer.source import rewrite_source

_SYMBOL_FIELD_NAMES = {
    "attr",
    "fill",
    "hatch_border_algorithm",
    "layer_type",
    "layerselection",
    "mode",
    "plot_on_all_layers_selection",
    "shape",
    "style",
    "type",
    "via_type",
}


def _serialize_atom(value: Any, *, symbol: bool = False) -> Any:
    if isinstance(value, enum.Enum):
        return SexpSymbol(str(value.value))
    if isinstance(value, bool):
        return SexpSymbol("yes" if value else "no")
    if isinstance(value, str) and symbol:
        try:
            return SexpSymbol(value)
        except ValueError:
            return value
    if isinstance(value, (str, int, float)):
        return value
    raise TypeError(f"Cannot serialize {value!r} as an S-expression atom")


def _serialize_list_model(tag: str, model: BaseModel) -> list[Any]:
    node: list[Any] = [SexpSymbol(tag)]
    spec = MODEL_SPECS.get(type(model), ModelSpec())
    for field_name in type(model).model_fields:
        value = getattr(model, field_name)
        if field_name == "unlocked":
            if value:
                node.append(SexpSymbol("unlocked"))
            continue
        if value is None:
            continue
        is_symbol = field_name in spec.positional_symbol_fields
        node.append(_serialize_atom(value, symbol=is_symbol))
    return node


def _serialize_mapping(tag: str, value: dict[str, Any]) -> list[Any]:
    node: list[Any] = [SexpSymbol(tag)]
    required = value.get("_requireds")
    if required is None and "_required" in value:
        required = [value["_required"]]
    if tag == "layer" and required and "addsublayer" in required:
        node.append(_serialize_atom(required[0]))
        sublayer_fields = ("thickness", "material", "epsilon_r", "loss_tangent")
        for key, child in value.items():
            if key in {"_required", "_requireds", "_items", *sublayer_fields}:
                continue
            node.extend(_serialize_raw_field(key, child))

        field_values = {
            key: child if isinstance(child, list) else [child]
            for key in sublayer_fields
            if (child := value.get(key)) is not None
        }
        layer_count = max((len(items) for items in field_values.values()), default=0)
        for index in range(layer_count):
            if index:
                node.append(SexpSymbol("addsublayer"))
            for key in sublayer_fields:
                items = field_values.get(key, [])
                if index >= len(items):
                    continue
                item = items[index]
                parts = item if isinstance(item, list) else [item]
                child_node: list[Any] = [SexpSymbol(key)]
                child_node.extend(
                    (
                        SexpSymbol(part)
                        if isinstance(part, str) and part == "locked"
                        else _serialize_raw_value(part)
                    )
                    for part in parts
                )
                node.append(child_node)
        return node
    for item in required or []:
        node.append(
            _serialize_atom(
                item, symbol=isinstance(item, str) and item in {"yes", "no"}
            )
        )
    for key, child in value.items():
        if key in {"_required", "_requireds", "_items"}:
            continue
        node.extend(_serialize_raw_field(key, child))
    for item in value.get("_items", []):
        node.append(_serialize_raw_value(item))
    return node


def _serialize_raw_value(value: Any, *, symbol: bool = False) -> Any:
    if isinstance(value, BaseModel):
        return _serialize_model(value)
    if isinstance(value, dict):
        if len(value) == 1:
            key, child = next(iter(value.items()))
            return _serialize_mapping(
                str(key), child if isinstance(child, dict) else {"_required": child}
            )
        return [_serialize_raw_value(item) for item in value.values()]
    if isinstance(value, list):
        return [_serialize_raw_value(item) for item in value]
    if isinstance(value, str) and value in {"yes", "no"}:
        symbol = True
    return _serialize_atom(value, symbol=symbol)


def _serialize_raw_field(field_name: str, value: Any) -> list[list[Any]]:
    if value is None:
        return []
    if (
        isinstance(value, list)
        and value
        and all(isinstance(item, dict) for item in value)
    ):
        return [_serialize_mapping(field_name, item) for item in value]
    if (
        isinstance(value, list)
        and value
        and all(
            isinstance(item, list)
            and all(not isinstance(part, (dict, list, BaseModel)) for part in item)
            for item in value
        )
    ):
        return [
            [SexpSymbol(field_name)]
            + [
                _serialize_raw_value(part, symbol=field_name in _SYMBOL_FIELD_NAMES)
                for part in item
            ]
            for item in value
        ]
    if isinstance(value, dict):
        return [_serialize_mapping(field_name, value)]
    if (
        isinstance(value, list)
        and any(isinstance(item, list) for item in value)
        and any(not isinstance(item, list) for item in value)
    ):
        repeated_values: list[Any] = []
        for item in value:
            if isinstance(item, list) and all(
                not isinstance(part, (dict, list, BaseModel)) for part in item
            ):
                repeated_values.extend(item)
            else:
                repeated_values.append(item)
        return [
            [
                SexpSymbol(field_name),
                _serialize_raw_value(item, symbol=field_name in _SYMBOL_FIELD_NAMES),
            ]
            for item in repeated_values
        ]
    if isinstance(value, list):
        return [
            [SexpSymbol(field_name)]
            + [
                _serialize_raw_value(item, symbol=field_name in _SYMBOL_FIELD_NAMES)
                for item in value
            ]
        ]
    return [
        [
            SexpSymbol(field_name),
            _serialize_raw_value(value, symbol=field_name in _SYMBOL_FIELD_NAMES),
        ]
    ]


def _serialize_points(tag: str, points: list[Point]) -> list[Any]:
    return [
        SexpSymbol(tag),
        *[[SexpSymbol("xy"), point.x, point.y] for point in points],
    ]


def _serialize_field(model: BaseModel, field_name: str, value: Any) -> list[list[Any]]:
    model_type = type(model)
    field_info = model_type.model_fields[field_name]
    tag = field_info.serialization_alias or field_info.alias or field_name

    if model_type is pcb_types.Pcb and field_name == "layers":
        return [
            [
                SexpSymbol("layers"),
                *[_serialize_list_model("_anonymous", layer)[1:] for layer in value],
            ]
        ]
    if isinstance(model, pcb_types.PolyPrimitive) and field_name == "points":
        return [
            [
                SexpSymbol("pts"),
                *[[SexpSymbol("xy"), point.x, point.y] for point in value],
            ]
        ]
    if isinstance(model, pcb_types.Zone) and field_name == "polygon":
        return [[SexpSymbol("polygon"), _serialize_points("pts", value)]]
    if isinstance(model, pcb_types.Justify):
        return []

    if (
        isinstance(value, list)
        and value
        and all(isinstance(item, BaseModel) for item in value)
    ):
        return [_serialize_model(item) for item in value]

    if isinstance(value, (BaseListModel, Point)):
        return [_serialize_list_model(tag, value)]
    if isinstance(value, BaseModel):
        if (
            isinstance(value, pcb_types.Justify)
            and value.horizontal is None
            and value.vertical is None
            and not value.mirror
        ):
            return []
        return [_serialize_model(value, tag=tag)]
    if isinstance(value, dict):
        return [_serialize_mapping(tag, value)]
    if isinstance(value, list):
        return [
            [SexpSymbol(tag)]
            + [
                _serialize_atom(item, symbol=field_name in _SYMBOL_FIELD_NAMES)
                for item in value
            ]
        ]
    is_symbol = field_name in _SYMBOL_FIELD_NAMES and not isinstance(
        model, pcb_types.StackupLayer
    )
    return [
        [
            SexpSymbol(tag),
            _serialize_atom(value, symbol=is_symbol),
        ]
    ]


def _serialize_model(model: BaseModel, *, tag: str | None = None) -> list[Any]:
    model_type = type(model)
    spec = MODEL_SPECS.get(model_type, ModelSpec())
    tag = tag or spec.tag
    if tag is None:
        raise TypeError(f"No PCB S-expression tag registered for {model_type.__name__}")

    if isinstance(model, pcb_types.Justify):
        node: list[Any] = [SexpSymbol(tag)]
        if model.horizontal is not None:
            node.append(SexpSymbol(model.horizontal))
        if model.vertical is not None:
            node.append(SexpSymbol(model.vertical))
        if model.mirror:
            node.append(SexpSymbol("mirror"))
        return node

    if isinstance(model, pcb_types.PadDrill):
        node = [SexpSymbol(tag)]
        if model.shape is not None:
            node.append(SexpSymbol(model.shape))
        if model.diameter is not None:
            node.append(model.diameter)
        elif model.width is not None and model.height is not None:
            node.extend((model.width, model.height))
        if model.offset is not None:
            node.append(_serialize_list_model("offset", model.offset))
        return node

    if isinstance(model, pcb_types.ZoneFill):
        node = [SexpSymbol(tag), SexpSymbol("yes" if model.yes else "no")]
        for field_name in model_type.model_fields:
            if field_name == "yes":
                continue
            value = getattr(model, field_name)
            if value is not None:
                node.extend(_serialize_field(model, field_name, value))
        return node

    if isinstance(model, pcb_types.PrimitiveBase):
        node = [SexpSymbol(tag)]
        if model.locked is not None:
            node.append(
                [
                    SexpSymbol("locked"),
                    SexpSymbol("yes" if model.locked else "no"),
                ]
            )
        for field_name in ("start", "mid", "center", "end", "points"):
            value = getattr(model, field_name, None)
            if value is None:
                continue
            if field_name == "points":
                node.append(_serialize_points("pts", value))
            else:
                node.append(_serialize_list_model(field_name, value))
        if model.stroke is not None:
            node.append(_serialize_model(model.stroke, tag="stroke"))
        if model.width is not None:
            node.append([SexpSymbol("width"), model.width])
        fill = getattr(model, "fill", None)
        if fill is not None:
            node.append([SexpSymbol("fill"), _serialize_atom(fill, symbol=True)])
        if model.layer is not None:
            node.append([SexpSymbol("layer"), model.layer])
        if model.tstamp is not None:
            node.append([SexpSymbol("tstamp"), model.tstamp])
        for field_name, value in (model.model_extra or {}).items():
            node.extend(_serialize_raw_field(field_name, value))
        return node

    if isinstance(model, pcb_types.Zone):
        node = [SexpSymbol(tag)]
        if model.net is not None:
            node.append([SexpSymbol("net"), _serialize_atom(model.net)])
        if not isinstance(model.net, str) and model.net_name is not None:
            node.append([SexpSymbol("net_name"), model.net_name])
        if model.layer is not None:
            node.append([SexpSymbol("layer"), model.layer])
        elif model.layers:
            node.append([SexpSymbol("layers"), *model.layers])
        extras = dict(model.model_extra or {})
        for field_name in ("uuid", "tstamp"):
            if field_name in extras:
                node.extend(_serialize_raw_field(field_name, extras.pop(field_name)))
        if model.name is not None:
            node.append([SexpSymbol("name"), model.name])
        if model.priority:
            node.append([SexpSymbol("priority"), model.priority])
        node.append(_serialize_model(model.hatch, tag="hatch"))
        if model.connect_pads is not None:
            node.append(_serialize_model(model.connect_pads, tag="connect_pads"))
        if model.min_thickness is not None:
            node.append([SexpSymbol("min_thickness"), model.min_thickness])
        if not model.filled_areas_thickness:
            node.append([SexpSymbol("filled_areas_thickness"), SexpSymbol("no")])
        if model.fill is not None:
            node.append(_serialize_model(model.fill, tag="fill"))
        if model.polygon:
            node.append(
                [SexpSymbol("polygon"), _serialize_points("pts", model.polygon)]
            )
        if model.locked is not None:
            node.append(
                [
                    SexpSymbol("locked"),
                    SexpSymbol("yes" if model.locked else "no"),
                ]
            )
        if model.tstamp is not None:
            node.append([SexpSymbol("tstamp"), model.tstamp])
        for field_name, value in extras.items():
            node.extend(_serialize_raw_field(field_name, value))
        return node

    if isinstance(model, pcb_types.TrackVia):
        node = [SexpSymbol(tag)]
        if model.via_type != "through":
            node.append(SexpSymbol(model.via_type))
        if model.locked:
            node.append([SexpSymbol("locked"), SexpSymbol("yes")])
        node.append([SexpSymbol("at"), model.at.x, model.at.y])
        node.append([SexpSymbol("size"), model.size])
        if model.drill is not None:
            node.append([SexpSymbol("drill"), model.drill])
        if model.layers:
            node.append([SexpSymbol("layers"), *model.layers])
        for field_name in (
            "remove_unused_layers",
            "keep_end_layers",
            "zone_layer_connections",
            "untented_top",
            "untented_bottom",
            "solder_mask_margin",
            "free",
        ):
            value = getattr(model, field_name)
            if value is not None:
                node.extend(_serialize_field(model, field_name, value))
        extras = dict(model.model_extra or {})
        for field_name in ("uuid", "tstamp"):
            extras.pop(field_name, None)
        for field_name, value in extras.items():
            node.extend(_serialize_raw_field(field_name, value))
        if model.net is not None:
            node.append([SexpSymbol("net"), _serialize_atom(model.net)])
        if model.tstamp is not None:
            node.append([SexpSymbol("tstamp"), model.tstamp])
        model_extras = model.model_extra or {}
        if "uuid" in model_extras:
            node.extend(_serialize_raw_field("uuid", model_extras["uuid"]))
        elif "tstamp" in model_extras:
            node.extend(_serialize_raw_field("tstamp", model_extras["tstamp"]))
        return node

    node = [SexpSymbol(tag)]
    consumed = set(spec.positional_fields) | set(spec.injected)
    for field_name in spec.positional_fields:
        value = getattr(model, field_name)
        if (
            isinstance(model, pcb_types.TrackVia)
            and field_name == "via_type"
            and value == "through"
        ):
            continue
        if value is not None:
            is_symbol = field_name in spec.positional_symbol_fields
            node.append(_serialize_atom(value, symbol=is_symbol))

    for field_name in model_type.model_fields:
        if field_name in consumed:
            continue
        value = getattr(model, field_name)
        if value is None or value == []:
            continue
        node.extend(_serialize_field(model, field_name, value))

    for field_name, value in (model.model_extra or {}).items():
        node.extend(_serialize_raw_field(field_name, value))
    return node


def serialize_document(
    document: pcb_types.Pcb | pcb_types.Footprint,
    *,
    source: str | None = None,
    original: pcb_types.Pcb | pcb_types.Footprint | None = None,
) -> str:
    """Serialize a PCB, preserving unchanged source nodes when possible."""
    if not isinstance(document, (pcb_types.Pcb, pcb_types.Footprint)):
        raise TypeError("serialize_document expects a Pcb or Footprint model")
    serialized = _serialize_model(document)
    if source is None and original is None:
        return format_kicad_sexp(serialized) + "\n"
    if source is None or original is None or type(original) is not type(document):
        raise ValueError(
            "source and a matching original model must be provided together"
        )
    rewritten = rewrite_source(source, _serialize_model(original), serialized)

    # A source-preserving rewrite must never silently omit a model change. Keep
    # canonical serialization available for explicitly supplied bare models,
    # but fail safely for a parsed document if a future syntax shape cannot be
    # patched yet.
    from pykicad.parser.declarative import parse_document

    reparsed = parse_document(rewritten)
    if type(reparsed) is not type(document) or not _equivalent_at_kicad_precision(
        reparsed.model_dump(mode="python", by_alias=True),
        document.model_dump(mode="python", by_alias=True),
    ):
        raise ValueError(
            "Could not preserve the original source while applying every model change. "
            "Pass document.model to write_to_string() to request a canonical rewrite."
        )
    return rewritten


def _equivalent_at_kicad_precision(actual: Any, expected: Any) -> bool:
    """Compare models while allowing only KiCad's numeric output precision."""

    if isinstance(actual, dict) and isinstance(expected, dict):
        return actual.keys() == expected.keys() and all(
            _equivalent_at_kicad_precision(actual[key], expected[key]) for key in actual
        )
    if isinstance(actual, (list, tuple)) and isinstance(expected, (list, tuple)):
        return len(actual) == len(expected) and all(
            _equivalent_at_kicad_precision(actual_value, expected_value)
            for actual_value, expected_value in zip(actual, expected)
        )
    if (
        isinstance(actual, (int, float))
        and not isinstance(actual, bool)
        and isinstance(expected, (int, float))
        and not isinstance(expected, bool)
        and (isinstance(actual, float) or isinstance(expected, float))
    ):
        return math.isclose(actual, expected, rel_tol=5e-10, abs_tol=5e-17)
    return actual == expected
