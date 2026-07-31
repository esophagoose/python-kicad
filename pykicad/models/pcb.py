from __future__ import annotations

import enum
from pathlib import Path
from typing import Annotated, Any, Dict, List, Literal, Optional, Union

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PrivateAttr,
    field_validator,
    model_validator,
)

from .base import BaseListModel, Point

PageValue = Union[str, List[Union[str, float]]]


def _flatten_scalar(value: Any) -> Any:
    if isinstance(value, list) and len(value) == 1:
        return _flatten_scalar(value[0])
    return value


def _flatten_all_scalars(value: Any) -> List[Any]:
    if isinstance(value, list):
        flattened: List[Any] = []
        for item in value:
            flattened.extend(_flatten_all_scalars(item))
        return flattened
    return [value]


def _required_values(data: Dict[str, Any]) -> List[Any]:
    if "_requireds" in data:
        values = data["_requireds"]
    elif "_required" in data:
        values = [data["_required"]]
    else:
        values = []
    return [_flatten_scalar(value) for value in values]


def _extract_points(data: Any) -> List[Point]:
    if isinstance(data, dict):
        if "pts" in data:
            return _extract_points(data["pts"])
        if "xy" in data:
            xy_items = data["xy"]
            if not isinstance(xy_items, list):
                xy_items = [xy_items]
            elif xy_items and all(not isinstance(item, (dict, list, BaseModel)) for item in xy_items):
                xy_items = [xy_items]
            return [Point.model_validate(item) for item in xy_items]
        if "xys" in data:
            xy_items = data["xys"]
            if not isinstance(xy_items, list):
                xy_items = [xy_items]
            elif xy_items and all(not isinstance(item, (dict, list, BaseModel)) for item in xy_items):
                xy_items = [xy_items]
            return [Point.model_validate(item) for item in xy_items]
    if isinstance(data, list):
        return [Point.model_validate(item) for item in data]
    return []


def _split_layer_flags(data: Any) -> Any:
    if not isinstance(data, dict):
        return data
    data = dict(data)
    layer = data.get("layer")
    if not isinstance(layer, list) or not layer:
        return data
    data["layer"] = layer[0]
    if "knockout" in layer[1:]:
        data["knockout"] = True
    return data


class PcbModel(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)


class Position(BaseListModel):
    x: float
    y: float
    angle: float = 0.0

    @model_validator(mode="before")
    @classmethod
    def convert(cls, data: Any) -> Any:
        if isinstance(data, list):
            data = [item for item in data if isinstance(item, (int, float))]
            if len(data) < 2:
                return data
            return {
                "x": data[0],
                "y": data[1],
                "angle": data[2] if len(data) > 2 else 0.0,
            }
        return data


class Size(BaseListModel):
    width: float
    height: float


class FontSize(BaseListModel):
    width: float
    height: float


class Font(PcbModel):
    size: Optional[FontSize] = None
    thickness: Optional[float] = None


class Effects(PcbModel):
    font: Optional[Font] = None
    hide: Optional[bool] = None


class General(PcbModel):
    thickness: Optional[float] = None
    legacy_teardrops: Optional[bool] = None


class Layer(BaseListModel):
    number: int
    name: str
    layer_type: str
    user_name: Optional[str] = None


class StackupLayer(PcbModel):
    name: str
    number: Optional[int] = None
    type: Optional[str] = None
    color: Optional[str] = None
    thickness: Optional[float] = None
    material: Optional[str] = None
    epsilon_r: Optional[float] = None
    loss_tangent: Optional[float] = None

    @model_validator(mode="before")
    @classmethod
    def convert(cls, data: Any) -> Any:
        if isinstance(data, list):
            return {
                "name": data[0],
                "number": data[1] if len(data) > 1 else None,
            }
        if isinstance(data, dict):
            if len(data) == 1:
                key = next(iter(data.keys()))
                value = next(iter(data.values()))
                if isinstance(value, dict) and key not in cls.model_fields:
                    data = dict(value)
                    data["name"] = key
                else:
                    data = dict(data)
            else:
                data = dict(data)
            required = _required_values(data)
            if required:
                data.setdefault("name", required[0])
            if len(required) > 1:
                data.setdefault("number", required[1])
            if "thickness" in data and isinstance(data["thickness"], list):
                values = [value for value in _flatten_all_scalars(data["thickness"]) if isinstance(value, (int, float))]
                if values:
                    data["thickness"] = sum(values)
            if "materials" in data and "material" not in data:
                materials = [str(value) for value in _flatten_all_scalars(data["materials"]) if value is not None]
                if materials:
                    data["material"] = materials[0]
            if "epsilon_rs" in data and "epsilon_r" not in data:
                values = [value for value in _flatten_all_scalars(data["epsilon_rs"]) if isinstance(value, (int, float))]
                if values:
                    data["epsilon_r"] = values[0]
            if "loss_tangents" in data and "loss_tangent" not in data:
                values = [value for value in _flatten_all_scalars(data["loss_tangents"]) if isinstance(value, (int, float))]
                if values:
                    data["loss_tangent"] = values[0]
            return data
        return data


class Stackup(PcbModel):
    layers: List[StackupLayer] = Field(default_factory=list)
    copper_finish: Optional[str] = None
    dielectric_constraints: Optional[bool] = None
    edge_connector: Optional[str] = None
    castellated_pads: Optional[bool] = None
    edge_plating: Optional[bool] = None


class PcbPlotParams(PcbModel):
    layerselection: Optional[Union[str, int]] = None
    plot_on_all_layers_selection: Optional[Union[str, int]] = None
    disableapertmacros: Optional[bool] = None
    usegerberextensions: Optional[bool] = None
    usegerberattributes: Optional[bool] = None
    usegerberadvancedattributes: Optional[bool] = None
    creategerberjobfile: Optional[bool] = None
    svguseinch: Optional[bool] = None
    svgprecision: Optional[int] = None
    excludeedgelayer: Optional[bool] = None
    plotframeref: Optional[bool] = None
    viasonmask: Optional[bool] = None
    mode: Optional[int] = None
    useauxorigin: Optional[bool] = None
    hpglpennumber: Optional[int] = None
    hpglpenspeed: Optional[int] = None
    hpglpendiameter: Optional[float] = None
    pdf_front_fp_property_popups: Optional[bool] = None
    pdf_back_fp_property_popups: Optional[bool] = None
    pdf_metadata: Optional[bool] = None
    pdf_single_document: Optional[bool] = None
    dxfpolygonmode: Optional[bool] = None
    dxfimperialunits: Optional[bool] = None
    dxfusepcbnewfont: Optional[bool] = None
    psnegative: Optional[bool] = None
    psa4output: Optional[bool] = None
    plotreference: Optional[bool] = None
    plotvalue: Optional[bool] = None
    plotinvisibletext: Optional[bool] = None
    plot_black_and_white: Optional[bool] = None
    sketchpadsonfab: Optional[bool] = None
    plotpadnumbers: Optional[bool] = None
    hidednponfab: Optional[bool] = None
    sketchdnponfab: Optional[bool] = None
    crossoutdnponfab: Optional[bool] = None
    subtractmaskfromsilk: Optional[bool] = None
    outputformat: Optional[int] = None
    mirror: Optional[bool] = None
    drillshape: Optional[int] = None
    scaleselection: Optional[int] = None
    outputdirectory: Optional[str] = None


class Setup(PcbModel):
    stackup: Optional[Stackup] = None
    pad_to_mask_clearance: Optional[float] = None
    solder_mask_min_width: Optional[float] = None
    pad_to_paste_clearance: Optional[float] = None
    pad_to_paste_clearance_ratio: Optional[float] = None
    allow_soldermask_bridges_in_footprints: Optional[bool] = None
    tenting: Optional["BoardSideSettings"] = None
    covering: Optional["BoardSideSettings"] = None
    plugging: Optional["BoardSideSettings"] = None
    capping: Optional[bool] = None
    filling: Optional[bool] = None
    aux_axis_origin: Optional[Point] = None
    grid_origin: Optional[Point] = None
    pcbplotparams: Optional[PcbPlotParams] = None


class Net(BaseListModel):
    code: Optional[int] = None
    name: str

    @model_validator(mode="before")
    @classmethod
    def convert(cls, data: Any) -> Any:
        if isinstance(data, str):
            return {"name": data}
        if isinstance(data, int):
            return {"code": data, "name": str(data)}
        if isinstance(data, dict):
            data = dict(data)
            required = _required_values(data)
            if required:
                if isinstance(required[0], int):
                    data.setdefault("code", required[0])
                    if len(required) > 1:
                        data.setdefault("name", str(required[1]))
                else:
                    data.setdefault("name", str(required[0]))
            return data
        return super().convert(data)


class Property(PcbModel):
    name: str
    value: str
    at: Optional[Position] = None
    layer: Optional[str] = None
    tstamp: Optional[str] = None
    effects: Optional[Effects] = None
    hide: Optional[bool] = None
    unlocked: Optional[bool] = None
    knockout: Optional[bool] = None

    @model_validator(mode="before")
    @classmethod
    def split_layer_flags(cls, data: Any) -> Any:
        return _split_layer_flags(data)


class FpText(PcbModel):
    name: str
    value: str
    at: Optional[Position] = None
    unlocked: Optional[bool] = None
    layer: Optional[str] = None
    tstamp: Optional[str] = None
    effects: Optional[Effects] = None
    knockout: Optional[bool] = None

    @model_validator(mode="before")
    @classmethod
    def split_layer_flags(cls, data: Any) -> Any:
        return _split_layer_flags(data)


class NetRef(BaseListModel):
    code: Optional[int] = None
    name: Optional[str] = None

    @model_validator(mode="before")
    @classmethod
    def convert(cls, data: Any) -> Any:
        if isinstance(data, str):
            return {"name": data}
        if isinstance(data, int):
            return {"code": data}
        if isinstance(data, dict):
            data = dict(data)
            required = _required_values(data)
            if required:
                if isinstance(required[0], int):
                    data.setdefault("code", required[0])
                    if len(required) > 1:
                        data.setdefault("name", str(required[1]))
                else:
                    data.setdefault("name", str(required[0]))
            return data
        return super().convert(data)


class BoardSideSettings(PcbModel):
    front: Optional[bool] = None
    back: Optional[bool] = None

    @model_validator(mode="before")
    @classmethod
    def convert(cls, data: Any) -> Any:
        if isinstance(data, str):
            data = [data]

        if isinstance(data, list):
            values = {_flatten_scalar(item) for item in data}
            return {
                "front": "front" in values,
                "back": "back" in values,
            }

        if isinstance(data, dict):
            data = dict(data)
            required = _required_values(data)
            if required:
                values = {_flatten_scalar(item) for item in required}
                data.setdefault("front", "front" in values)
                data.setdefault("back", "back" in values)
            return data

        return data


class PadDrill(PcbModel):
    shape: Optional[str] = None
    diameter: Optional[float] = None
    width: Optional[float] = None
    height: Optional[float] = None
    offset: Optional[Point] = None

    @model_validator(mode="before")
    @classmethod
    def convert(cls, data: Any) -> Any:
        if isinstance(data, (int, float)):
            return {"diameter": float(data)}
        if isinstance(data, list):
            required = [_flatten_scalar(value) for value in data]
            data = {"_requireds": required}
        if isinstance(data, dict):
            data = dict(data)
            required = _required_values(data)
            if required:
                if isinstance(required[0], str):
                    data.setdefault("shape", required[0])
                    numeric = required[1:]
                else:
                    numeric = required

                if len(numeric) == 1:
                    data.setdefault("diameter", float(numeric[0]))
                elif len(numeric) >= 2:
                    data.setdefault("width", float(numeric[0]))
                    data.setdefault("height", float(numeric[1]))
            return data
        return data


class PrimitiveBase(PcbModel):
    locked: Optional[bool] = None
    layer: Optional[str] = None
    width: Optional[float] = None
    tstamp: Optional[str] = None


class LinePrimitive(PrimitiveBase):
    start: Point
    end: Point


class RectPrimitive(PrimitiveBase):
    start: Point
    end: Point
    fill: Optional[str] = None


class CirclePrimitive(PrimitiveBase):
    center: Point
    end: Point
    fill: Optional[str] = None


class ArcPrimitive(PrimitiveBase):
    start: Point
    mid: Point
    end: Point


class PolyPrimitive(PrimitiveBase):
    points: List[Point] = Field(default_factory=list)
    fill: Optional[str] = None

    @model_validator(mode="before")
    @classmethod
    def convert(cls, data: Any) -> Any:
        if isinstance(data, dict):
            data = dict(data)
            if "pts" in data or "xy" in data or "xys" in data:
                data["points"] = _extract_points(data)
            return data
        return data


class Pad(PcbModel):
    number: str
    pad_type: str
    shape: str
    at: Optional[Position] = None
    size: Optional[Size] = None
    drill: Optional[PadDrill] = None
    layers: List[str] = Field(default_factory=list)
    remove_unused_layers: Optional[bool] = None
    keep_end_layers: Optional[bool] = None
    locked: Optional[bool] = None
    roundrect_rratio: Optional[float] = None
    die_length: Optional[float] = None
    net: Optional[NetRef] = None
    tstamp: Optional[str] = None


class Footprint(PcbModel):
    name: str
    description: Optional[str] = Field(default=None, alias="descr")
    layer: Optional[str] = None
    at: Optional[Position] = None
    property: List[Property] = Field(default_factory=list)
    fp_text: List[FpText] = Field(default_factory=list)
    fp_line: List[LinePrimitive] = Field(default_factory=list)
    fp_rect: List[RectPrimitive] = Field(default_factory=list)
    fp_arc: List[ArcPrimitive] = Field(default_factory=list)
    fp_circle: List[CirclePrimitive] = Field(default_factory=list)
    fp_poly: List[PolyPrimitive] = Field(default_factory=list)
    pads: List[Pad] = Field(default_factory=list)
    embedded_fonts: Optional[bool] = None
    exclude_from_bom: Optional[bool] = None
    exclude_from_pos_files: Optional[bool] = None
    tedit: Optional[str] = None
    tstamp: Optional[str] = None
    uuid: Optional[str] = None

    @field_validator("tedit", mode="before")
    @classmethod
    def preserve_tedit(cls, value: Any) -> Any:
        if value is None or isinstance(value, str):
            return value
        return getattr(value, "raw", str(value))


class GraphicText(PcbModel):
    graphic_type: Literal["gr_text"] = Field(default="gr_text", alias="_graphic_type")
    text: str
    at: Optional[Position] = None
    layer: Optional[str] = None
    knockout: Optional[bool] = None
    tstamp: Optional[str] = None
    effects: Optional[Effects] = None

    @model_validator(mode="before")
    @classmethod
    def convert(cls, data: Any) -> Any:
        if isinstance(data, dict):
            data = dict(data)
            unknown_items = [
                (key, value)
                for key, value in data.items()
                if key not in cls.model_fields and key != "_graphic_type" and isinstance(value, dict)
            ]
            if len(unknown_items) == 1 and "text" not in data:
                key, value = unknown_items[0]
                data = dict(value)
                data["text"] = key
            required = _required_values(data)
            if required:
                data.setdefault("text", required[0])
            if "layer" in data and isinstance(data["layer"], list):
                layer_values = [_flatten_scalar(value) for value in data["layer"]]
                if layer_values:
                    data["layer"] = layer_values[0]
                if any(value == "knockout" for value in layer_values[1:]):
                    data["knockout"] = True
            return data
        return data


class GraphicLine(LinePrimitive):
    graphic_type: Literal["gr_line"] = Field(default="gr_line", alias="_graphic_type")


class GraphicRect(RectPrimitive):
    graphic_type: Literal["gr_rect"] = Field(default="gr_rect", alias="_graphic_type")


class GraphicCircle(CirclePrimitive):
    graphic_type: Literal["gr_circle"] = Field(default="gr_circle", alias="_graphic_type")


class GraphicArc(ArcPrimitive):
    graphic_type: Literal["gr_arc"] = Field(default="gr_arc", alias="_graphic_type")


class GraphicPoly(PolyPrimitive):
    graphic_type: Literal["gr_poly"] = Field(default="gr_poly", alias="_graphic_type")


GraphicItem = Annotated[
    Union[GraphicText, GraphicRect, GraphicLine, GraphicCircle, GraphicArc, GraphicPoly],
    Field(discriminator="graphic_type"),
]


class Segment(PcbModel):
    track_type: Literal["segment"] = Field(default="segment", alias="_track_type")
    start: Point
    end: Point
    width: float
    layer: str
    layers: List[str] = Field(default_factory=list)
    net: Optional[Union[int, str]] = None
    locked: Optional[bool] = None
    tstamp: Optional[str] = None
    uuid: Optional[str] = None

    @model_validator(mode="before")
    @classmethod
    def accept_layer_list(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        data = dict(data)
        layers = data.get("layers")
        if "layer" not in data and isinstance(layers, list) and layers:
            data["layer"] = layers[0]
        return data


class TrackVia(PcbModel):
    track_type: Literal["via"] = Field(default="via", alias="_track_type")
    via_type: str = "through"
    at: Position
    size: float
    drill: Optional[float] = None
    layers: List[str] = Field(default_factory=list)
    remove_unused_layers: Optional[bool] = None
    keep_end_layers: Optional[bool] = None
    zone_layer_connections: Optional[Union[bool, List[str]]] = None
    untented_top: Optional[bool] = None
    untented_bottom: Optional[bool] = None
    solder_mask_margin: Optional[float] = None
    free: Optional[bool] = None
    locked: Optional[bool] = None
    net: Optional[Union[int, str]] = None
    tstamp: Optional[str] = None

    @field_validator("zone_layer_connections", mode="before")
    @classmethod
    def normalize_zone_layer_connections(cls, value: Any) -> Any:
        if isinstance(value, str) and value.lower() not in {
            "yes",
            "no",
            "true",
            "false",
        }:
            return [value]
        return value


class Arc(PcbModel):
    track_type: Literal["arc"] = Field(default="arc", alias="_track_type")
    start: Point
    mid: Point
    end: Point
    width: float
    layer: str
    net: Optional[Union[int, str]] = None
    locked: Optional[bool] = None
    tstamp: Optional[str] = None


TrackItem = Annotated[Union[Segment, TrackVia, Arc], Field(discriminator="track_type")]


class HatchStyle(enum.Enum):
    NONE = "none"
    EDGE = "edge"
    FULL = "full"


class Hatch(PcbModel):
    style: HatchStyle
    pitch: float

    @model_validator(mode="before")
    @classmethod
    def convert(cls, data: Any) -> Any:
        if isinstance(data, list):
            return {"style": data[0], "pitch": data[1]}
        if isinstance(data, dict):
            data = dict(data)
            required = _required_values(data)
            if required:
                data.setdefault("style", required[0])
            if len(required) > 1:
                data.setdefault("pitch", required[1])
            return data
        return data


class ConnectPads(PcbModel):
    clearance: Optional[float] = None


class ZoneFill(PcbModel):
    yes: bool = True
    mode: Optional[str] = None
    thermal_gap: Optional[float] = None
    thermal_bridge_width: Optional[float] = None
    smoothing: Optional[str] = None
    radius: Optional[float] = None
    island_removal_mode: Optional[int] = None
    island_area_min: Optional[float] = None
    hatch_thickness: Optional[float] = None
    hatch_gap: Optional[float] = None
    hatch_orientation: Optional[float] = None
    hatch_smoothing_level: Optional[int] = None
    hatch_smoothing_value: Optional[float] = None
    hatch_border_algorithm: Optional[Union[int, str]] = None
    hatch_min_hole_area: Optional[float] = None

    @model_validator(mode="before")
    @classmethod
    def convert(cls, data: Any) -> Any:
        if isinstance(data, dict):
            data = dict(data)
            if "_required" in data and "yes" not in data:
                data["yes"] = data.pop("_required")
            elif "_requireds" in data and "yes" not in data:
                requireds = data.pop("_requireds")
                if requireds:
                    data["yes"] = requireds[0]
            elif "yes" not in data:
                data["yes"] = "yes"
            return data
        return data


class Zone(PcbModel):
    net: Optional[Union[int, str]] = None
    net_name: Optional[str] = None
    name: Optional[str] = None
    layer: Optional[str] = None
    layers: List[str] = Field(default_factory=list)
    priority: int = 0
    hatch: Hatch
    connect_pads: Optional[ConnectPads] = None
    min_thickness: Optional[float] = None
    filled_areas_thickness: bool = True
    fill: Optional[ZoneFill] = None
    polygon: List[Point] = Field(default_factory=list)
    locked: Optional[bool] = None
    tstamp: Optional[str] = None

    @model_validator(mode="before")
    @classmethod
    def convert(cls, data: Any) -> Any:
        if isinstance(data, dict):
            data = dict(data)
            if "layers" in data:
                if isinstance(data["layers"], str):
                    data["layers"] = [data["layers"]]
            elif "layer" in data:
                data["layers"] = [data["layer"]]
            if "net_name" not in data and isinstance(data.get("net"), str):
                data["net_name"] = data["net"]
            if "polygon" in data:
                data["polygon"] = _extract_points(data["polygon"])
            return data
        return data


class Group(PcbModel):
    name: str
    locked: Optional[bool] = None
    id: Optional[str] = None
    uuid: Optional[str] = None
    members: List[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def require_identifier(self) -> "Group":
        if self.id is None and self.uuid is None:
            raise ValueError("group requires either id or uuid")
        return self

    @property
    def identifier(self) -> str:
        assert self.uuid is not None or self.id is not None
        return self.uuid if self.uuid is not None else self.id  # type: ignore[return-value]


class Pcb(PcbModel):
    _kicad_source: Optional[str] = PrivateAttr(default=None)
    _kicad_snapshot: Optional[Dict[str, Any]] = PrivateAttr(default=None)

    version: int
    generator: str
    generator_version: Optional[str] = None
    general: Optional[General] = None
    paper: Optional[PageValue] = None
    layers: List[Layer] = Field(default_factory=list)
    # setup: Optional[Setup] = None
    property: List[Property] = Field(default_factory=list)
    net: List[Net] = Field(default_factory=list)
    footprint: List[Footprint] = Field(default_factory=list)
    graphic_item: List[GraphicItem] = Field(default_factory=list)
    track: List[TrackItem] = Field(default_factory=list)
    embedded_fonts: Optional[bool] = None
    zone: List[Zone] = Field(default_factory=list)
    group: List[Group] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def split_legacy_generator(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        data = dict(data)
        generator = data.get("generator")
        if isinstance(generator, list) and generator:
            data["generator"] = generator[0]
            if len(generator) > 1 and "generator_version" not in data:
                data["generator_version"] = generator[1]
        return data

    @field_validator("generator_version", mode="before")
    @classmethod
    def preserve_generator_version(cls, value: Any) -> Any:
        if value is None or isinstance(value, str):
            return value
        return getattr(value, "raw", str(value))

    def _snapshot_state(self) -> Dict[str, Any]:
        return self.model_dump(mode="python", by_alias=True)

    def _remember_kicad_source(self, content: str) -> None:
        self._kicad_source = content
        self._kicad_snapshot = self._snapshot_state()

    def to_kicad_pcb(self) -> str:
        if self._kicad_source is None or self._kicad_snapshot is None:
            raise ValueError(
                "Exact PCB writing is only available for boards loaded via read_from_file() "
                "or read_from_string()."
            )

        if self._snapshot_state() != self._kicad_snapshot:
            raise ValueError(
                "This PCB model has changed since it was parsed, and structured PCB "
                "serialization is not implemented yet."
            )

        return self._kicad_source

    def write_kicad_pcb(
        self,
        path: str | Path,
        *,
        encoding: str = "utf-8",
    ) -> Path:
        output_path = Path(path)
        output_path.write_text(self.to_kicad_pcb(), encoding=encoding)
        return output_path

    def to_svg(
        self,
        *,
        padding: float = 10.0,
        background: str = "#ffffff",
        include_text: bool = True,
    ) -> str:
        from pykicad.svg import pcb_to_svg

        return pcb_to_svg(
            self,
            padding=padding,
            background=background,
            include_text=include_text,
        )

    def write_svg(
        self,
        path: str | Path,
        *,
        padding: float = 10.0,
        background: str = "#ffffff",
        include_text: bool = True,
        encoding: str = "utf-8",
    ) -> Path:
        output_path = Path(path)
        output_path.write_text(
            self.to_svg(
                padding=padding,
                background=background,
                include_text=include_text,
            ),
            encoding=encoding,
        )
        return output_path
