from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re
from typing import Any, Callable, TypeAlias, get_args, get_origin

from pydantic import BaseModel

import pykicad.models.netlist as kicad_netlist
import pykicad.models.pcb as pcb_types
import pykicad.models.schematic as sch_types


DocumentModel: TypeAlias = pcb_types.Pcb | sch_types.Schematic | kicad_netlist.Netlist
ParserFn: TypeAlias = Callable[[list[Any]], Any]


class IntAtom(int):
    """An integer atom that retains its exact source spelling."""

    raw: str

    def __new__(cls, raw: str) -> "IntAtom":
        value = super().__new__(cls, int(raw, 10))
        value.raw = raw
        return value


class FloatAtom(float):
    """A floating-point atom that retains its exact source spelling."""

    raw: str

    def __new__(cls, raw: str) -> "FloatAtom":
        value = super().__new__(cls, float(raw))
        value.raw = raw
        return value


_INTEGER_ATOM = re.compile(r"[+-]?\d+\Z")
_FLOAT_ATOM = re.compile(
    r"[+-]?(?:(?:\d+\.\d*|\.\d+)(?:[eE][+-]?\d+)?|\d+[eE][+-]?\d+)\Z"
)


def _parse_atom(raw: str) -> str | IntAtom | FloatAtom:
    if _INTEGER_ATOM.fullmatch(raw):
        return IntAtom(raw)
    if _FLOAT_ATOM.fullmatch(raw):
        return FloatAtom(raw)
    return raw


def parse_sexp(content: str) -> list[Any]:
    """Parse an s-expression while preserving every atom's source spelling."""
    outer: list[Any] = []
    stack: list[list[Any]] = [outer]
    token: list[str] = []
    quote: str | None = None
    quoted: list[str] = []
    index = 0

    def flush_token() -> None:
        if token:
            stack[-1].append(_parse_atom("".join(token)))
            token.clear()

    while index < len(content):
        character = content[index]
        if quote is not None:
            if character == "\\" and index + 1 < len(content):
                following = content[index + 1]
                if following in {'"', "'", "\\"}:
                    quoted.append(following)
                else:
                    quoted.extend((character, following))
                index += 2
                continue
            if character == quote:
                stack[-1].append("".join(quoted))
                quoted.clear()
                quote = None
            else:
                quoted.append(character)
            index += 1
            continue

        if character in {'"', "'"}:
            flush_token()
            quote = character
        elif character == "(":
            flush_token()
            child: list[Any] = []
            stack[-1].append(child)
            stack.append(child)
        elif character == ")":
            flush_token()
            if len(stack) == 1:
                raise ValueError("Unexpected ')' in S-expression")
            stack.pop()
        elif character.isspace():
            flush_token()
        else:
            token.append(character)
        index += 1

    if quote is not None:
        raise ValueError("Unclosed quote in S-expression")
    flush_token()
    if len(stack) != 1:
        raise ValueError("Unclosed '(' in S-expression")
    if len(outer) == 1 and isinstance(outer[0], list):
        return outer[0]
    return outer


@dataclass(frozen=True)
class TagRule:
    field: str
    many: bool = False
    model: type[BaseModel] | None = None
    parser: ParserFn | None = None


@dataclass(frozen=True)
class ModelSpec:
    positional_fields: tuple[str, ...] = ()
    injected: dict[str, Any] = field(default_factory=dict)
    tag_rules: dict[str, TagRule] = field(default_factory=dict)


def _is_named_node(item: Any) -> bool:
    return isinstance(item, list) and bool(item) and isinstance(item[0], str)


def _parse_anonymous_list(item: list[Any]) -> Any:
    result: list[Any] = []
    for value in item:
        if isinstance(value, list):
            if _is_named_node(value):
                result.append({value[0]: _parse_node_body(value[1:])})
            else:
                result.append(_parse_anonymous_list(value))
        else:
            result.append(value)
    return result


def _append_value(data: dict[str, Any], key: str, value: Any) -> None:
    if key not in data:
        data[key] = value
        return
    existing = data[key]
    if (
        isinstance(existing, list)
        and any(isinstance(item, (dict, list, BaseModel)) for item in existing)
    ):
        existing.append(value)
    else:
        data[key] = [existing, value]


def _append_many(data: dict[str, Any], key: str, value: Any) -> None:
    data.setdefault(key, []).append(value)


def _as_collection_value(value: Any) -> list[Any]:
    if isinstance(value, list):
        return value
    return [value]


def _set_required(data: dict[str, Any], values: list[Any]) -> None:
    if not values:
        return
    if len(values) == 1:
        data["_required"] = values[0]
    else:
        data["_requireds"] = values


def _parse_node_body(items: list[Any]) -> Any:
    if not items:
        return "yes"

    positionals: list[Any] = []
    named_children: list[list[Any]] = []
    anonymous_lists: list[list[Any]] = []

    for item in items:
        if _is_named_node(item):
            named_children.append(item)
        elif isinstance(item, list):
            anonymous_lists.append(item)
        else:
            positionals.append(item)

    if not named_children and not anonymous_lists:
        if len(positionals) == 1:
            return positionals[0]
        return positionals

    if not named_children and not positionals:
        return [_parse_anonymous_list(item) for item in anonymous_lists]

    data: dict[str, Any] = {}
    _set_required(data, positionals)

    if anonymous_lists:
        data["_items"] = [_parse_anonymous_list(item) for item in anonymous_lists]

    for child in named_children:
        _append_value(data, child[0], _parse_node_body(child[1:]))

    return data


def _strip_annotated(annotation: Any) -> Any:
    while get_origin(annotation) is not None and str(get_origin(annotation)) == "<class 'typing.Annotated'>":
        annotation = get_args(annotation)[0]
    return annotation


def _field_details(model_type: type[BaseModel], field_name: str) -> tuple[bool, type[BaseModel] | None]:
    field_info = model_type.model_fields.get(field_name)
    if field_info is None:
        return False, None

    annotation = _strip_annotated(field_info.annotation)
    origin = get_origin(annotation)
    is_collection = origin in (list, tuple, set)

    if is_collection:
        args = get_args(annotation)
        if not args:
            return True, None
        annotation = _strip_annotated(args[0])

    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return is_collection, annotation

    return is_collection, None


def _parse_name_value_node(node: list[Any]) -> dict[str, Any]:
    return {
        "name": str(node[1]),
        "value": str(node[2]) if len(node) > 2 else "",
    }


def _parse_property_node(node: list[Any]) -> dict[str, Any]:
    data = {
        "name": str(node[1]),
        "value": str(node[2]) if len(node) > 2 else "",
    }
    for child in node[3:]:
        if _is_named_node(child):
            if child[0] == "effects":
                data[child[0]] = _parse_model(sch_types.Effects, child)
            else:
                data[child[0]] = _parse_node_body(child[1:])
    return data


def _parse_fields_block(node: list[Any]) -> dict[str, str]:
    fields: dict[str, str] = {}
    for child in node[1:]:
        if _is_named_node(child) and child[0] == "field" and len(child) > 2:
            fields[str(child[1])] = str(child[2])
    return fields


def _parse_footprints_block(node: list[Any]) -> list[str]:
    footprints: list[str] = []
    for child in node[1:]:
        if _is_named_node(child) and child[0] == "fp" and len(child) > 1:
            footprints.append(str(child[1]))
    return footprints


def _parse_section(
    node: list[Any],
    item_tag: str,
    model_type: type[BaseModel],
) -> list[Any]:
    return [
        _parse_model(model_type, child)
        for child in node[1:]
        if _is_named_node(child) and child[0] == item_tag
    ]


def _parse_libraries_section(node: list[Any]) -> Any:
    libraries = _parse_section(node, "library", kicad_netlist.Library)
    if len(libraries) == 1:
        return libraries[0]
    return libraries


def _parse_lib_symbols(node: list[Any]) -> list[Any]:
    return [
        _parse_model(sch_types.LibrarySymbol, child)
        for child in node[1:]
        if _is_named_node(child) and child[0] == "symbol"
    ]


def _apply_tag_rule(
    parent_model: type[BaseModel],
    rule: TagRule,
    node: list[Any],
) -> Any:
    if rule.parser is not None:
        return rule.parser(node)

    _, inferred_model = _field_details(parent_model, rule.field)
    child_model = rule.model or inferred_model
    if child_model is not None:
        return _parse_model(child_model, node)

    return _parse_node_body(node[1:])


def _parse_model(model_type: type[BaseModel], node: list[Any]) -> Any:
    spec = MODEL_SPECS.get(model_type, ModelSpec())
    data: dict[str, Any] = dict(spec.injected)
    positional_values: list[Any] = []
    saw_named_children = False

    for item in node[1:]:
        if _is_named_node(item):
            saw_named_children = True
            tag = item[0]
            rule = spec.tag_rules.get(tag)
            if rule is not None:
                value = _apply_tag_rule(model_type, rule, item)
                if rule.many:
                    _append_many(data, rule.field, value)
                else:
                    data[rule.field] = value
                continue

            is_collection, inferred_model = _field_details(model_type, tag)
            if inferred_model is not None:
                value = _parse_model(inferred_model, item)
            else:
                value = _parse_node_body(item[1:])
            if is_collection and inferred_model is not None:
                _append_many(data, tag, value)
            elif is_collection:
                data[tag] = _as_collection_value(value)
            else:
                _append_value(data, tag, value)
            continue

        if isinstance(item, list):
            positional_values.append(_parse_anonymous_list(item))
        else:
            positional_values.append(item)

    if (
        not saw_named_children
        and positional_values
        and not spec.positional_fields
        and not spec.injected
    ):
        return model_type.model_validate(positional_values)

    assigned = 0
    for field_name, value in zip(spec.positional_fields, positional_values):
        data[field_name] = value
        assigned += 1

    _set_required(data, positional_values[assigned:])
    return model_type.model_validate(data)


def parse_document_sexp(sexp: list[Any]) -> DocumentModel:
    if not _is_named_node(sexp):
        raise ValueError("Document root must be an s-expression list.")

    root = sexp[0]
    if root == "kicad_pcb":
        return _parse_model(pcb_types.Pcb, sexp)
    if root == "kicad_sch":
        return _parse_model(sch_types.Schematic, sexp)
    if root == "export":
        return _parse_model(kicad_netlist.Netlist, sexp)

    supported = ", ".join(sorted(("export", "kicad_pcb", "kicad_sch")))
    raise ValueError(f"Unsupported KiCad document root {root!r}. Supported roots: {supported}.")


def read_from_string(content: str) -> DocumentModel:
    document = parse_document_sexp(parse_sexp(content))
    if isinstance(document, pcb_types.Pcb):
        document._remember_kicad_source(content)
    return document


def read_from_file(file_path: str | Path) -> DocumentModel:
    return read_from_string(Path(file_path).read_text(encoding="utf-8"))


def write_to_string(document: DocumentModel) -> str:
    if isinstance(document, pcb_types.Pcb):
        return document.to_kicad_pcb()

    raise ValueError("Writing is currently only supported for KiCad PCB documents.")


def write_to_file(document: DocumentModel, file_path: str | Path) -> Path:
    output_path = Path(file_path)
    output_path.write_text(write_to_string(document), encoding="utf-8")
    return output_path


MODEL_SPECS: dict[type[BaseModel], ModelSpec] = {
    pcb_types.Property: ModelSpec(positional_fields=("name", "value")),
    pcb_types.FpText: ModelSpec(positional_fields=("name", "value")),
    pcb_types.Pad: ModelSpec(positional_fields=("number", "pad_type", "shape")),
    pcb_types.Footprint: ModelSpec(
        positional_fields=("name",),
        tag_rules={
            "pad": TagRule("pads", many=True),
        },
    ),
    pcb_types.GraphicText: ModelSpec(
        positional_fields=("text",),
        injected={"graphic_type": "gr_text"},
    ),
    pcb_types.GraphicLine: ModelSpec(injected={"graphic_type": "gr_line"}),
    pcb_types.GraphicRect: ModelSpec(injected={"graphic_type": "gr_rect"}),
    pcb_types.GraphicCircle: ModelSpec(injected={"graphic_type": "gr_circle"}),
    pcb_types.GraphicArc: ModelSpec(injected={"graphic_type": "gr_arc"}),
    pcb_types.GraphicPoly: ModelSpec(injected={"graphic_type": "gr_poly"}),
    pcb_types.Segment: ModelSpec(injected={"track_type": "segment"}),
    pcb_types.TrackVia: ModelSpec(
        positional_fields=("via_type",),
        injected={"track_type": "via"},
    ),
    pcb_types.Arc: ModelSpec(injected={"track_type": "arc"}),
    pcb_types.Group: ModelSpec(positional_fields=("name",)),
    pcb_types.Zone: ModelSpec(
        tag_rules={
            "polygon": TagRule("polygon", parser=lambda node: _parse_node_body(node[1:])),
        },
    ),
    pcb_types.Pcb: ModelSpec(
        tag_rules={
            "general": TagRule("general", model=pcb_types.General),
            "layers": TagRule("layers", parser=lambda node: _parse_node_body(node[1:])),
            "gr_text": TagRule("graphic_item", many=True, model=pcb_types.GraphicText),
            "gr_line": TagRule("graphic_item", many=True, model=pcb_types.GraphicLine),
            "gr_rect": TagRule("graphic_item", many=True, model=pcb_types.GraphicRect),
            "gr_circle": TagRule("graphic_item", many=True, model=pcb_types.GraphicCircle),
            "gr_arc": TagRule("graphic_item", many=True, model=pcb_types.GraphicArc),
            "gr_poly": TagRule("graphic_item", many=True, model=pcb_types.GraphicPoly),
            "segment": TagRule("track", many=True, model=pcb_types.Segment),
            "via": TagRule("track", many=True, model=pcb_types.TrackVia),
            "arc": TagRule("track", many=True, model=pcb_types.Arc),
        },
    ),
    sch_types.Property: ModelSpec(positional_fields=("name", "value")),
    sch_types.Comment: ModelSpec(positional_fields=("number", "value")),
    sch_types.Effects: ModelSpec(
        tag_rules={
            "justify": TagRule("justify", model=sch_types.Justify),
        },
    ),
    sch_types.LibrarySymbol: ModelSpec(
        positional_fields=("library",),
        tag_rules={
            "property": TagRule("properties", many=True, parser=_parse_property_node),
            "symbol": TagRule("symbols", many=True),
        },
    ),
    sch_types.SymbolUnit: ModelSpec(
        positional_fields=("name",),
        tag_rules={
            "pin": TagRule("pins", many=True),
            "polyline": TagRule("polyline"),
            "rectangle": TagRule("rectangle"),
        },
    ),
    sch_types.Pin: ModelSpec(positional_fields=("type", "line")),
    sch_types.Text: ModelSpec(positional_fields=("text",)),
    sch_types.Label: ModelSpec(positional_fields=("name",)),
    sch_types.TitleBlock: ModelSpec(
        tag_rules={
            "comment": TagRule("comments", many=True, model=sch_types.Comment),
        },
    ),
    sch_types.SchematicSymbol: ModelSpec(
        tag_rules={
            "property": TagRule("properties", many=True, parser=_parse_property_node),
        },
    ),
    sch_types.Schematic: ModelSpec(
        tag_rules={
            "symbol": TagRule("symbols", many=True),
            "wire": TagRule("wires", many=True),
            "junction": TagRule("junctions", many=True),
            "label": TagRule("labels", many=True),
            "global_label": TagRule("global_labels", many=True, model=sch_types.Label),
            "hierarchical_label": TagRule(
                "hierarchical_labels",
                many=True,
                model=sch_types.Label,
            ),
            "lib_symbols": TagRule("lib_symbols", parser=_parse_lib_symbols),
        },
    ),
    kicad_netlist.Comment: ModelSpec(positional_fields=("number", "value")),
    kicad_netlist.Pin: ModelSpec(positional_fields=("num", "name", "type")),
    kicad_netlist.Net: ModelSpec(
        positional_fields=("code", "name"),
        tag_rules={
            "class": TagRule("class_name"),
            "node": TagRule("nodes", many=True, model=kicad_netlist.Node),
        },
    ),
    kicad_netlist.Node: ModelSpec(positional_fields=("ref", "pin")),
    kicad_netlist.Sheet: ModelSpec(),
    kicad_netlist.Design: ModelSpec(),
    kicad_netlist.Component: ModelSpec(
        tag_rules={
            "fields": TagRule("fields", parser=_parse_fields_block),
            "property": TagRule("property", many=True, parser=_parse_name_value_node),
        },
    ),
    kicad_netlist.LibPart: ModelSpec(
        tag_rules={
            "fields": TagRule("fields", parser=_parse_fields_block),
            "footprints": TagRule("footprints", parser=_parse_footprints_block),
            "pins": TagRule(
                "pins",
                parser=lambda node: _parse_section(node, "pin", kicad_netlist.Pin),
            ),
        },
    ),
    kicad_netlist.Netlist: ModelSpec(
        tag_rules={
            "components": TagRule(
                "components",
                parser=lambda node: _parse_section(node, "comp", kicad_netlist.Component),
            ),
            "libparts": TagRule(
                "libparts",
                parser=lambda node: _parse_section(node, "libpart", kicad_netlist.LibPart),
            ),
            "libraries": TagRule("libraries", parser=_parse_libraries_section),
            "nets": TagRule(
                "nets",
                parser=lambda node: _parse_section(node, "net", kicad_netlist.Net),
            ),
        },
    ),
}
