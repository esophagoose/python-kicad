"""PCB and footprint authoring services."""

from __future__ import annotations

from dataclasses import dataclass
import enum
from pathlib import Path
from typing import Any, Iterator, Mapping
import uuid as uuid_lib

from pydantic import BaseModel

from pykicad.models.base import Point
from pykicad.models.pcb import (
    BoardSideSettings,
    ConnectPads,
    Effects,
    Font,
    FontSize,
    Footprint,
    FpText,
    General,
    GraphicArc,
    GraphicLine,
    GraphicRect,
    GraphicText,
    Hatch,
    HatchStyle,
    Justify,
    Layer,
    LinePrimitive,
    Net,
    NetRef,
    Pad,
    PadDrill,
    Pcb,
    PolyPrimitive,
    Position,
    PrimitiveBase,
    Property,
    Setup,
    Size,
    Stroke,
    TrackVia,
    Zone,
    ZoneFill,
)


class BoardSide(str, enum.Enum):
    """The board face used when placing authored footprints."""

    FRONT = "front"
    BACK = "back"


def _board_side_prefix(side: BoardSide) -> str:
    return "F" if side is BoardSide.FRONT else "B"


def new_uuid() -> str:
    """Return a KiCad-compatible UUID for a newly authored object."""

    return str(uuid_lib.uuid4())


def text_effects(
    *,
    width: float = 0.75,
    height: float = 0.75,
    thickness: float | None = 0.12,
    justify: Justify | None = None,
) -> Effects:
    """Create text styling commonly used by authored KiCad documents."""

    return Effects(
        font=Font(
            size=FontSize(width=width, height=height),
            thickness=thickness,
        ),
        justify=justify,
    )


def _board_side(value: BoardSide | str) -> BoardSide:
    if isinstance(value, BoardSide):
        return value
    normalized = value.lower()
    if normalized in {"front", "f"}:
        return BoardSide.FRONT
    if normalized in {"back", "bottom", "b"}:
        return BoardSide.BACK
    raise ValueError(f"Unsupported board side: {value}")


def _side_prefix(layer: str | None) -> str | None:
    if layer and (layer.startswith("F.") or layer.startswith("B.")):
        return layer[0]
    return None


def _map_side_layer(layer: str, prefix: str) -> str:
    if layer.startswith("*."):
        return layer
    if layer.startswith("F.") or layer.startswith("B."):
        return f"{prefix}.{layer.split('.', 1)[1]}"
    return layer


def _mirrored_position(position: Position) -> Position:
    return Position(
        x=-position.x,
        y=position.y,
        angle=-position.angle,
        unlocked=position.unlocked,
    )


def _mirrored_point(point: Point) -> Point:
    return Point(x=-point.x, y=point.y)


def _regenerate_identifiers(value: Any) -> None:
    """Replace UUID-like identifiers recursively without changing the template."""
    if isinstance(value, BaseModel):
        extras = value.model_extra or {}
        identifier_fields = [
            field_name
            for field_name in ("uuid", "tstamp")
            if (
                field_name in type(value).model_fields
                and getattr(value, field_name) is not None
            )
            or (field_name in extras and extras[field_name] is not None)
        ]
        if identifier_fields:
            identifier = new_uuid()
            for field_name in identifier_fields:
                if field_name in type(value).model_fields:
                    setattr(value, field_name, identifier)
                if field_name in extras:
                    extras[field_name] = identifier

        for field_name in type(value).model_fields:
            if field_name not in {"uuid", "tstamp"}:
                _regenerate_identifiers(getattr(value, field_name))
        for field_name, child in extras.items():
            if field_name not in {"uuid", "tstamp"}:
                _regenerate_identifiers(child)
        return

    if isinstance(value, dict):
        identifier_fields = [
            field_name
            for field_name in ("uuid", "tstamp")
            if field_name in value and value[field_name] is not None
        ]
        if identifier_fields:
            identifier = new_uuid()
            for field_name in identifier_fields:
                value[field_name] = identifier
        for field_name, child in value.items():
            if field_name not in {"uuid", "tstamp"}:
                _regenerate_identifiers(child)
        return

    if isinstance(value, list):
        for child in value:
            _regenerate_identifiers(child)


@dataclass
class FootprintBuilder:
    """Mutable authoring operations around a footprint model."""

    model: Footprint

    @classmethod
    def create(
        cls,
        name: str,
        *,
        description: str | None = None,
        side: BoardSide | str = BoardSide.FRONT,
    ) -> "FootprintBuilder":
        board_side = _board_side(side)
        return cls(
            Footprint(
                name=name,
                description=description,
                layer=f"{_board_side_prefix(board_side)}.Cu",
                uuid=new_uuid(),
            )
        )

    def build(self) -> Footprint:
        return self.model

    def iter_text(self) -> Iterator[Property | FpText]:
        yield from self.model.property
        yield from self.model.fp_text

    def iter_graphics(self) -> Iterator[PrimitiveBase]:
        yield from self.model.fp_line
        yield from self.model.fp_rect
        yield from self.model.fp_arc
        yield from self.model.fp_circle
        yield from self.model.fp_poly

    def get_property(self, name: str) -> Property | None:
        return next((item for item in self.model.property if item.name == name), None)

    def set_property(
        self,
        name: str,
        value: str,
        *,
        at: Position | None = None,
        layer: str | None = None,
        hide: bool | None = None,
        effects: Effects | None = None,
    ) -> Property:
        item = self.get_property(name)
        if item is None:
            item = Property(
                name=name,
                value=value,
                at=at,
                layer=layer,
                hide=hide,
                effects=effects or text_effects(),
                uuid=new_uuid(),
            )
            self.model.property.append(item)
            return item

        item.value = value
        if at is not None:
            item.at = at
        if layer is not None:
            item.layer = layer
        if hide is not None:
            item.hide = hide
        if effects is not None:
            item.effects = effects
        return item

    @property
    def reference(self) -> Property | FpText | None:
        modern = self.get_property("Reference")
        if modern is not None:
            return modern
        return next(
            (item for item in self.model.fp_text if item.name.lower() == "reference"),
            None,
        )

    def set_reference(
        self,
        value: str,
        *,
        at: Position | None = None,
        layer: str | None = None,
        effects: Effects | None = None,
    ) -> Property | FpText:
        item = self.reference
        if item is None:
            return self.set_property(
                "Reference", value, at=at, layer=layer, effects=effects
            )
        item.value = value
        if at is not None:
            item.at = at
        if layer is not None:
            item.layer = layer
        if effects is not None:
            item.effects = effects
        return item

    def for_board(self) -> "FootprintBuilder":
        footprint = self.model.model_copy(deep=True)
        if footprint.model_extra:
            for field_name in ("version", "generator", "generator_version"):
                footprint.model_extra.pop(field_name, None)
        return FootprintBuilder(footprint)

    def instantiate(
        self,
        *,
        reference: str,
        at: Position,
        side: BoardSide | str = BoardSide.FRONT,
        reference_at: Position | None = None,
        reference_layer: str | None = None,
        reference_effects: Effects | None = None,
    ) -> "FootprintBuilder":
        """Create an independent, uniquely identified board instance."""
        instance = self.for_board()
        _regenerate_identifiers(instance.model)
        extras = instance.model.model_extra or {}
        if (
            instance.model.uuid is None
            and instance.model.tstamp is None
            and not extras.get("uuid")
            and not extras.get("tstamp")
        ):
            instance.model.uuid = new_uuid()

        for pad in instance.model.pads:
            pad.net = None

        existing_reference = instance.reference
        if existing_reference is None:
            reference_at = reference_at or Position(x=0, y=0)
            reference_layer = reference_layer or "F.SilkS"
        instance.set_reference(
            reference,
            at=reference_at,
            layer=reference_layer,
            effects=reference_effects,
        )
        return instance.place(at, side=side)

    def mirror_x(self) -> "FootprintBuilder":
        for item in self.iter_text():
            if item.at is not None:
                item.at = _mirrored_position(item.at)
        for item in self.iter_graphics():
            for attribute in ("start", "end", "center", "mid"):
                point = getattr(item, attribute, None)
                if isinstance(point, Point):
                    setattr(item, attribute, _mirrored_point(point))
            if isinstance(item, PolyPrimitive):
                item.points = [_mirrored_point(point) for point in item.points]
        for pad in self.model.pads:
            if pad.at is not None:
                pad.at = _mirrored_position(pad.at)
        return self

    def place(
        self,
        at: Position,
        *,
        side: BoardSide | str = BoardSide.FRONT,
    ) -> "FootprintBuilder":
        board_side = _board_side(side)
        target_prefix = _board_side_prefix(board_side)
        source_prefix = _side_prefix(self.model.layer)
        if source_prefix is not None and source_prefix != target_prefix:
            self.mirror_x()

        self.model.layer = f"{target_prefix}.Cu"
        self.model.at = at
        for item in self.iter_text():
            if item.layer is not None:
                item.layer = _map_side_layer(item.layer, target_prefix)
            if item.effects is None:
                item.effects = text_effects()
            if item.effects.justify is None:
                item.effects.justify = Justify()
            item.effects.justify.mirror = board_side is BoardSide.BACK
        for item in self.iter_graphics():
            if item.layer is not None:
                item.layer = _map_side_layer(item.layer, target_prefix)
        for pad in self.model.pads:
            pad.layers = [_map_side_layer(layer, target_prefix) for layer in pad.layers]
        return self

    def pad_bounds(self) -> tuple[float, float, float, float] | None:
        sized_pads = [pad for pad in self.model.pads if pad.at is not None and pad.size]
        if not sized_pads:
            return None
        return (
            min(pad.at.x - pad.size.width / 2 for pad in sized_pads),
            min(pad.at.y - pad.size.height / 2 for pad in sized_pads),
            max(pad.at.x + pad.size.width / 2 for pad in sized_pads),
            max(pad.at.y + pad.size.height / 2 for pad in sized_pads),
        )

    def add_pad(
        self,
        number: str,
        *,
        pad_type: str,
        shape: str,
        at: Position,
        size: Size,
        layers: list[str],
        drill: PadDrill | None = None,
        net: NetRef | None = None,
    ) -> Pad:
        pad = Pad(
            number=number,
            pad_type=pad_type,
            shape=shape,
            at=at,
            size=size,
            drill=drill,
            layers=layers,
            net=net,
            uuid=new_uuid(),
        )
        self.model.pads.append(pad)
        return pad

    def add_line(
        self,
        start: Point,
        end: Point,
        *,
        layer: str,
        width: float = 0.12,
    ) -> LinePrimitive:
        line = LinePrimitive(
            start=start,
            end=end,
            stroke=Stroke(width=width),
            layer=layer,
            uuid=new_uuid(),
        )
        self.model.fp_line.append(line)
        return line


@dataclass
class PcbBuilder:
    """Mutable authoring operations around a PCB model."""

    model: Pcb

    @classmethod
    def create(
        cls,
        *,
        version: int = 20260206,
        generator: str = "python-kicad",
        generator_version: str | None = None,
        copper_layer_count: int = 2,
    ) -> "PcbBuilder":
        if copper_layer_count < 2 or copper_layer_count > 32:
            raise ValueError("copper_layer_count must be between 2 and 32")

        layers = [Layer(number=0, name="F.Cu", layer_type="signal")]
        for index in range(1, copper_layer_count - 1):
            layers.append(
                Layer(
                    number=2 * index + 2,
                    name=f"In{index}.Cu",
                    layer_type="signal",
                )
            )
        layers.extend(
            [
                Layer(number=2, name="B.Cu", layer_type="signal"),
                Layer(
                    number=9,
                    name="F.Adhes",
                    layer_type="user",
                    user_name="F.Adhesive",
                ),
                Layer(
                    number=11,
                    name="B.Adhes",
                    layer_type="user",
                    user_name="B.Adhesive",
                ),
                Layer(number=13, name="F.Paste", layer_type="user"),
                Layer(number=15, name="B.Paste", layer_type="user"),
                Layer(
                    number=5,
                    name="F.SilkS",
                    layer_type="user",
                    user_name="F.Silkscreen",
                ),
                Layer(
                    number=7,
                    name="B.SilkS",
                    layer_type="user",
                    user_name="B.Silkscreen",
                ),
                Layer(number=1, name="F.Mask", layer_type="user"),
                Layer(number=3, name="B.Mask", layer_type="user"),
                Layer(
                    number=17,
                    name="Dwgs.User",
                    layer_type="user",
                    user_name="User.Drawings",
                ),
                Layer(
                    number=19,
                    name="Cmts.User",
                    layer_type="user",
                    user_name="User.Comments",
                ),
                Layer(
                    number=21,
                    name="Eco1.User",
                    layer_type="user",
                    user_name="User.Eco1",
                ),
                Layer(
                    number=23,
                    name="Eco2.User",
                    layer_type="user",
                    user_name="User.Eco2",
                ),
                Layer(number=25, name="Edge.Cuts", layer_type="user"),
                Layer(number=27, name="Margin", layer_type="user"),
                Layer(
                    number=31,
                    name="F.CrtYd",
                    layer_type="user",
                    user_name="F.Courtyard",
                ),
                Layer(
                    number=29,
                    name="B.CrtYd",
                    layer_type="user",
                    user_name="B.Courtyard",
                ),
                Layer(number=35, name="F.Fab", layer_type="user"),
                Layer(number=33, name="B.Fab", layer_type="user"),
            ]
        )
        return cls(
            Pcb(
                version=version,
                generator=generator,
                generator_version=generator_version,
                general=General(thickness=1.6, legacy_teardrops=False),
                paper="A4",
                layers=layers,
                setup=Setup(
                    pad_to_mask_clearance=0.0,
                    allow_soldermask_bridges_in_footprints=False,
                    tenting=BoardSideSettings(front=True, back=True),
                ),
            )
        )

    def build(self) -> Pcb:
        return self.model

    @property
    def uses_named_nets(self) -> bool:
        return self.model.version >= 20260206

    def ensure_net(self, name: str) -> NetRef:
        existing = next((net for net in self.model.net if net.name == name), None)
        if self.uses_named_nets:
            return NetRef(name=name)
        if existing is None:
            existing = Net(
                code=max((net.code or 0 for net in self.model.net), default=0) + 1,
                name=name,
            )
            self.model.net.append(existing)
        return NetRef(code=existing.code, name=existing.name)

    def net_value(self, net: NetRef | str) -> int | str:
        reference = self.ensure_net(net) if isinstance(net, str) else net
        if self.uses_named_nets:
            if reference.name is None:
                raise ValueError("Named nets require a name")
            return reference.name
        if reference.code is None:
            raise ValueError("Legacy nets require a numeric code")
        return reference.code

    @property
    def copper_layers(self) -> list[Layer]:
        return [
            layer
            for layer in self.model.layers
            if layer.name in {"F.Cu", "B.Cu"}
            or (layer.name.startswith("In") and layer.name.endswith(".Cu"))
        ]

    def copper_layer(self, number: int) -> Layer:
        if number < 1:
            raise ValueError("Copper layer numbers are one-based")
        try:
            return self.copper_layers[number - 1]
        except IndexError as error:
            raise ValueError(f"Copper layer {number} is not available") from error

    def add_footprint(self, footprint: Footprint) -> Footprint:
        self.model.footprint.append(footprint)
        return footprint

    def add_footprint_template(
        self,
        template: Footprint,
        *,
        reference: str,
        at: Position,
        side: BoardSide | str = BoardSide.FRONT,
        pad_nets: Mapping[str, str] | None = None,
        reference_at: Position | None = None,
        reference_layer: str | None = None,
        reference_effects: Effects | None = None,
    ) -> Footprint:
        """Instantiate and add a reusable footprint template to the board."""
        footprint = (
            FootprintBuilder(template)
            .instantiate(
                reference=reference,
                at=at,
                side=side,
                reference_at=reference_at,
                reference_layer=reference_layer,
                reference_effects=reference_effects,
            )
            .build()
        )
        net_names = dict(pad_nets or {})
        available_pad_numbers = {pad.number for pad in footprint.pads}
        unknown_pad_numbers = sorted(set(net_names) - available_pad_numbers)
        if unknown_pad_numbers:
            unknown = ", ".join(repr(number) for number in unknown_pad_numbers)
            raise ValueError(f"Unknown footprint pad number(s): {unknown}")

        for pad in footprint.pads:
            net_name = net_names.get(pad.number)
            if net_name is not None:
                pad.net = self.ensure_net(net_name)
        return self.add_footprint(footprint)

    def add_footprint_file(
        self,
        path: str | Path,
        *,
        reference: str,
        at: Position,
        side: BoardSide | str = BoardSide.FRONT,
        pad_nets: Mapping[str, str] | None = None,
        reference_at: Position | None = None,
        reference_layer: str | None = None,
        reference_effects: Effects | None = None,
    ) -> Footprint:
        """Load a ``.kicad_mod`` file, instantiate it, and add it to the board."""
        from pykicad.io import read_from_file

        document = read_from_file(path)
        if not isinstance(document.model, Footprint):
            raise TypeError(f"Expected a KiCad footprint document: {path}")
        return self.add_footprint_template(
            document.model,
            reference=reference,
            at=at,
            side=side,
            pad_nets=pad_nets,
            reference_at=reference_at,
            reference_layer=reference_layer,
            reference_effects=reference_effects,
        )

    def add_graphic_line(
        self,
        start: Point,
        end: Point,
        *,
        layer: str,
        width: float = 0.1,
    ) -> GraphicLine:
        line = GraphicLine(
            start=start,
            end=end,
            stroke=Stroke(width=width),
            layer=layer,
            uuid=new_uuid(),
        )
        self.model.graphic_item.append(line)
        return line

    def add_graphic_arc(
        self,
        start: Point,
        mid: Point,
        end: Point,
        *,
        layer: str,
        width: float = 0.1,
    ) -> GraphicArc:
        arc = GraphicArc(
            start=start,
            mid=mid,
            end=end,
            stroke=Stroke(width=width),
            layer=layer,
            uuid=new_uuid(),
        )
        self.model.graphic_item.append(arc)
        return arc

    def add_graphic_rect(
        self,
        start: Point,
        end: Point,
        *,
        layer: str,
        width: float = 0.05,
        fill: str | None = "none",
    ) -> GraphicRect:
        rectangle = GraphicRect(
            start=start,
            end=end,
            stroke=Stroke(width=width),
            fill=fill,
            layer=layer,
            uuid=new_uuid(),
        )
        self.model.graphic_item.append(rectangle)
        return rectangle

    def add_graphic_text(
        self,
        text: str,
        at: Position,
        *,
        layer: str,
        effects: Effects | None = None,
    ) -> GraphicText:
        item = GraphicText(
            text=text,
            at=at,
            layer=layer,
            effects=effects or text_effects(),
            uuid=new_uuid(),
        )
        self.model.graphic_item.append(item)
        return item

    def add_via(
        self,
        at: Position,
        *,
        size: float,
        drill: float,
        net: NetRef | str,
        layers: list[str] | None = None,
    ) -> TrackVia:
        via = TrackVia(
            at=at,
            size=size,
            drill=drill,
            layers=layers or ["F.Cu", "B.Cu"],
            net=self.net_value(net),
            uuid=new_uuid(),
        )
        self.model.track.append(via)
        return via

    def add_zone(
        self,
        polygon: list[Point],
        *,
        layer: str,
        net: NetRef | str,
        hatch_style: HatchStyle = HatchStyle.EDGE,
        hatch_pitch: float = 0.5,
        clearance: float = 0.5,
        min_thickness: float = 0.25,
        fill: bool = True,
    ) -> Zone:
        reference = self.ensure_net(net) if isinstance(net, str) else net
        zone = Zone(
            net=self.net_value(reference),
            net_name=None if self.uses_named_nets else reference.name,
            layer=layer,
            hatch=Hatch(style=hatch_style, pitch=hatch_pitch),
            connect_pads=ConnectPads(clearance=clearance),
            min_thickness=min_thickness,
            fill=ZoneFill(yes=True) if fill else None,
            polygon=polygon,
            uuid=new_uuid(),
        )
        self.model.zone.append(zone)
        return zone
