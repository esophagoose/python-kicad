from enum import Enum
from typing import Annotated, Any, Dict, List, Optional, Union

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from .base import BaseListModel, Point

ColorType = tuple[int, int, int, float]
PageValue = Union[str, List[Union[str, float]]]


class SchematicModel(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)


def _get_points(points: Any) -> List["Point"]:
    if isinstance(points, dict):
        if "xy" in points:
            coordinates = points["xy"]
            if (
                isinstance(coordinates, list)
                and coordinates
                and all(not isinstance(item, (dict, list, BaseModel)) for item in coordinates)
            ):
                return [coordinates]
            return coordinates
        if "xys" in points:
            return points["xys"]
    return points


def _get_property(prop: Any) -> Dict[str, Any]:
    if isinstance(prop, dict) and "name" in prop and "value" in prop:
        return prop
    key = list(prop.keys())[0]
    return {
        "name": key,
        "value": prop[key]["_required"],
        "at": prop[key].get("at"),
        "effects": prop[key].get("effects"),
    }


class StrokeType(str, Enum):
    DEFAULT = "default"
    SOLID = "solid"
    DASH = "dash"
    DASHDOT = "dashdot"
    DOT = "dot"


class PinGraphic(str, Enum):
    LINE = "line"
    INVERTED = "inverted"
    CLOCK = "clock"
    INVERTED_CLOCK = "inverted_clock"
    INPUT_LOW = "input_low"
    CLOCK_LOW = "clock_low"
    OUTPUT_LOW = "output_low"
    EDGE_CLOCK_HIGH = "edge_clock_high"
    NON_LOGIC = "non_logic"


class FillType(str, Enum):
    NONE = "none"
    OUTLINE = "outline"
    BACKGROUND = "background"
    COLOR = "color"


class FontSize(BaseListModel):
    width: float
    height: float


class Font(SchematicModel):
    size: FontSize
    thickness: Optional[float] = None
    bold: Optional[bool] = None
    italic: Optional[bool] = None


class Justify(BaseListModel):
    horizontal: Optional[str] = None
    vertical: Optional[str] = None

    @model_validator(mode="before")
    @classmethod
    def accept_single_value(cls, data: Any) -> Any:
        if isinstance(data, str):
            return {"horizontal": data}
        return data


class Effects(SchematicModel):
    font: Optional[Font] = None
    justify: Optional[Justify] = None
    hide: bool = False


class Position(BaseListModel):
    x: float
    y: float
    angle: float = 0.0

    @model_validator(mode="before")
    @classmethod
    def parse_string(cls, data: Any) -> Any:
        if isinstance(data, str):
            cleaned = data.strip().replace("(", "").replace(")", "").replace(",", " ")
            parts = [p for p in cleaned.split() if p]
            if len(parts) >= 3:
                return [float(parts[0]), float(parts[1]), float(parts[2])]
        return data


class Points(SchematicModel):
    points: List[Point]


class Stroke(SchematicModel):
    width: float
    type: str = "default"


class Fill(SchematicModel):
    type: FillType
    color: Optional[ColorType] = None


class Polyline(SchematicModel):
    points: Annotated[List[Point], BeforeValidator(_get_points)] = Field(alias="pts")
    stroke: Stroke
    fill: Optional[Fill] = None
    uuid: Optional[str] = None


class Rectangle(SchematicModel):
    start: Point
    end: Point
    stroke: Stroke
    fill: Fill
    uuid: Optional[str] = None


class PinType(str, Enum):
    PASSIVE = "passive"
    INPUT = "input"
    OUTPUT = "output"
    TRI_STATE = "tri_state"
    POWER_IN = "power_in"
    POWER_OUT = "power_out"
    BIDIRECTIONAL = "bidirectional"
    OPEN_COLLECTOR = "open_collector"
    OPEN_EMITTER = "open_emitter"
    NO_CONNECT = "no_connect"
    UNSPECIFIED = "unspecified"
    FREE = "free"


class Property(SchematicModel):
    name: str
    value: str
    at: Optional[Position] = None
    effects: Optional[Effects] = None


class Pin(SchematicModel):
    type: PinType
    line: PinGraphic
    at: Position
    length: float
    name: str
    number: str
    effects: Optional[Effects] = None
    hide: Optional[bool] = None

    @model_validator(mode="before")
    @classmethod
    def convert(cls, data: Any) -> Any:
        if isinstance(data, dict):
            data = dict(data)
            if "key" in data and "type" not in data:
                data["type"] = data.pop("key")
            if "_required" in data and "line" not in data:
                data["line"] = data.pop("_required")
            if isinstance(data.get("name"), dict) and "_required" in data["name"]:
                data["name"] = data["name"]["_required"]
            if isinstance(data.get("number"), dict) and "_required" in data["number"]:
                data["number"] = data["number"]["_required"]
            return data
        return data


class SymbolUnit(SchematicModel):
    name: str
    library: Optional[str] = None
    polyline: Optional[Polyline] = None
    rectangle: Optional[Rectangle] = None
    pins: List[Pin] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def accept_name(cls, data: Any) -> Any:
        if isinstance(data, dict):
            data = dict(data)
            if "key" in data and "name" not in data:
                data["name"] = data.pop("key")
            return data
        return data


class LibrarySymbol(SchematicModel):
    library: str
    pin_numbers: Optional[Union[str, dict]] = None
    pin_names: Optional[Union[str, dict]] = None
    exclude_from_sim: Optional[bool] = None
    in_bom: Optional[bool] = None
    on_board: Optional[bool] = None
    properties: List[Annotated[Property, BeforeValidator(_get_property)]] = Field(
        default_factory=list
    )
    symbols: List[SymbolUnit] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def accept_name(cls, data: Any) -> Any:
        if isinstance(data, dict):
            data = dict(data)
            unknown_items = [
                (key, value)
                for key, value in data.items()
                if key not in cls.model_fields and isinstance(value, dict)
            ]
            if len(unknown_items) == 1 and "library" not in data:
                key, value = unknown_items[0]
                data = dict(value)
                data["library"] = key
            if "name" in data and "library" not in data:
                data["library"] = data.pop("name")
            return data
        return data


class Wire(SchematicModel):
    points: Annotated[List[Point], BeforeValidator(_get_points)] = Field(alias="pts")
    stroke: Stroke
    uuid: Optional[str] = None


class Junction(SchematicModel):
    at: Point
    diameter: float
    color: Optional[ColorType] = None
    uuid: Optional[str] = None


class Text(SchematicModel):
    text: str
    at: Point
    effects: Optional[Effects] = None
    uuid: Optional[str] = None


class SchematicSymbol(SchematicModel):
    lib_id: str
    at: Point
    unit: Optional[int] = None
    value: Optional[str] = None
    footprint: Optional[str] = None
    uuid: Optional[str] = None
    properties: List[Annotated[Property, BeforeValidator(_get_property)]] = Field(
        default_factory=list
    )


class Comment(SchematicModel):
    number: str
    value: str

    @field_validator("number", mode="before")
    @classmethod
    def preserve_number_text(cls, value: Any) -> str:
        return getattr(value, "raw", str(value))


class TitleBlock(SchematicModel):
    title: Optional[str] = None
    date: Optional[str] = None
    rev: Optional[str] = None
    company: Optional[str] = None
    comments: Optional[List[Comment]] = None


class Label(SchematicModel):
    name: str
    shape: Optional[str] = None
    at: Position
    fields_autoplaced: bool = False
    effects: Optional[Effects] = None
    uuid: Optional[str] = None

    @model_validator(mode="before")
    @classmethod
    def accept_name(cls, data: Any) -> Any:
        if isinstance(data, dict):
            data = dict(data)
            unknown_items = [
                (key, value)
                for key, value in data.items()
                if key not in cls.model_fields and isinstance(value, dict)
            ]
            if len(unknown_items) == 1 and "name" not in data:
                key, value = unknown_items[0]
                data = dict(value)
                data["name"] = key
            if "key" in data and "name" not in data:
                data["name"] = data.pop("key")
            return data
        return data


class Schematic(SchematicModel):
    version: int
    generator: str
    generator_version: Optional[str] = None
    uuid: Optional[str] = None
    paper: PageValue
    title_block: Optional[TitleBlock] = None
    lib_symbols: List[LibrarySymbol] = Field(default_factory=list)
    symbols: List[SchematicSymbol] = Field(default_factory=list)
    wires: List[Wire] = Field(default_factory=list)
    junctions: List[Junction] = Field(default_factory=list)
    polyline: List[Polyline] = Field(default_factory=list)
    text: List[Text] = Field(default_factory=list)
    global_labels: List[Label] = Field(default_factory=list)
    hierarchical_labels: List[Label] = Field(default_factory=list)
    labels: List[Label] = Field(default_factory=list)
    sheet_instances: Optional[Any] = None

    @field_validator("generator_version", mode="before")
    @classmethod
    def preserve_generator_version(cls, value: Any) -> Any:
        if value is None or isinstance(value, str):
            return value
        return getattr(value, "raw", str(value))

    @model_validator(mode="before")
    @classmethod
    def convert(cls, data: Any) -> Any:
        if isinstance(data, dict):
            data = dict(data)
            if "lib_symbols" in data and isinstance(data["lib_symbols"], dict):
                lib_symbols = data["lib_symbols"]
                if "symbols" in lib_symbols:
                    data["lib_symbols"] = lib_symbols["symbols"]
            return data
        return data
