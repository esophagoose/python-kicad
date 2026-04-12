from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator


class NetlistModel(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)


def _get_fields(data: Any) -> Dict[str, str]:
    if isinstance(data, dict):
        return data
    cleaned: Dict[str, str] = {}
    for field in data["fields"]:
        if list(field.keys())[0] != "name":
            continue
        cleaned.update(field)
    return cleaned


def _get_properties(data: Any) -> Dict[str, str]:
    if isinstance(data, dict):
        return data
    return {p["name"]: p["value"] for p in data}


class Comment(NetlistModel):
    number: str
    value: str


class TitleBlock(NetlistModel):
    title: Optional[str] = None
    company: Optional[str] = None
    rev: Optional[str] = None
    date: Optional[str] = None
    source: Optional[str] = None
    comments: List[Comment] = Field(default_factory=list)


class Sheet(NetlistModel):
    number: str
    name: str
    tstamps: str
    title_block: TitleBlock


class Design(NetlistModel):
    source: str
    date: str
    tool: str
    sheet: Optional[Sheet] = None


class LibSource(NetlistModel):
    lib: str
    part: str
    description: str


class SheetPath(NetlistModel):
    names: str
    tstamps: str


class Component(NetlistModel):
    refdes: str = Field(alias="ref")
    value: str
    footprint: Optional[str] = None
    datasheet: Optional[str] = None
    fields: Dict[str, str] = Field(default_factory=dict)
    libsource: LibSource
    property: Dict[str, str] = Field(default_factory=dict)
    sheetpath: Optional[SheetPath] = None

    @model_validator(mode="before")
    @classmethod
    def convert(cls, data: Any) -> Any:
        if isinstance(data, dict):
            data = dict(data)
            if "fields" in data:
                data["fields"] = _get_fields(data["fields"])
            if "property" in data:
                data["property"] = _get_properties(data["property"])
            return data
        return data


class Pin(NetlistModel):
    name: str
    index: str = Field(alias="num")
    type: str


class LibPart(NetlistModel):
    lib: str
    part: str
    description: str
    docs: Optional[str] = None
    footprints: List[str] = Field(default_factory=list)
    fields: Dict[str, str] = Field(default_factory=dict)
    pins: List[Pin] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def convert(cls, data: Any) -> Any:
        if isinstance(data, dict):
            data = dict(data)
            if "fields" in data:
                data["fields"] = _get_fields(data["fields"])
            return data
        return data


class Library(NetlistModel):
    logical: str
    uri: str


class Node(NetlistModel):
    ref: str
    pin: str
    pinfunction: Optional[str] = None
    pintype: Optional[str] = None


class Net(NetlistModel):
    code: str
    name: str
    class_name: str = ""
    nodes: List[Node] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def convert_class_field(cls, data: Any) -> Any:
        if isinstance(data, dict) and "class" in data:
            data = dict(data)
            data["class_name"] = data.pop("class")
        return data


class Netlist(NetlistModel):
    design: Design
    components: List[Component] = Field(default_factory=list)
    libparts: List[LibPart] = Field(default_factory=list)
    libraries: Library | List[Library]
    nets: List[Net] = Field(default_factory=list)
    version: str

    @model_validator(mode="before")
    @classmethod
    def convert(cls, data: Any) -> Any:
        if isinstance(data, dict):
            data = dict(data)
            if "components" in data and isinstance(data["components"], dict):
                data["components"] = data["components"].get("comps", [])
            if "libparts" in data and isinstance(data["libparts"], dict):
                data["libparts"] = data["libparts"].get("libparts", [])
            if "libraries" in data and isinstance(data["libraries"], dict):
                data["libraries"] = data["libraries"].get("library", data["libraries"])
            if "nets" in data and isinstance(data["nets"], dict):
                data["nets"] = data["nets"].get("nets", [])
            return data
        return data
