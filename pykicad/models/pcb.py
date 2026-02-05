from __future__ import annotations

from typing import Any, List, Optional, Union

from pydantic import BaseModel, Field, model_validator

from .base import BaseListModel, NamedModel


class Position(BaseListModel):
    x: float
    y: float
    angle: float = 0.0

    @model_validator(mode="before")
    @classmethod
    def convert(cls, data: Any) -> Any:
        if isinstance(data, list):
            data = [i for i in data if isinstance(i, (int, float))]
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


class Font(BaseModel):
    size: Optional[FontSize] = None
    thickness: Optional[float] = None


class Effects(BaseModel):
    font: Optional[Font] = None
    hide: Optional[bool] = None


class General(BaseModel):
    thickness: Optional[float] = None
    legacy_teardrops: Optional[bool] = None


class Layer(BaseListModel):
    number: int
    name: str
    layer_type: str
    user_name: Optional[str] = None


class PcbPlotParams(BaseModel):
    layerselection: Optional[Union[str, int]] = None
    plot_on_all_layers_selection: Optional[Union[str, int]] = None
    disableapertmacros: Optional[bool] = None
    usegerberextensions: Optional[bool] = None
    usegerberattributes: Optional[bool] = None
    usegerberadvancedattributes: Optional[bool] = None
    creategerberjobfile: Optional[bool] = None
    dashed_line_dash_ratio: Optional[float] = None
    dashed_line_gap_ratio: Optional[float] = None
    svgprecision: Optional[int] = None
    plotframeref: Optional[bool] = None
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


class Setup(BaseModel):
    pad_to_mask_clearance: Optional[float] = None
    allow_soldermask_bridges_in_footprints: Optional[bool] = None
    tenting: Optional[List[str]] = None
    pcbplotparams: Optional[PcbPlotParams] = None


class Net(BaseListModel):
    code: int
    name: str


class Property(NamedModel):
    name: str
    value: str = Field(alias="_required")
    at: Optional[Position] = None
    layer: Optional[str] = None
    uuid: Optional[str] = None
    effects: Optional[Effects] = None
    hide: Optional[bool] = None
    unlocked: Optional[bool] = None


class FpText(NamedModel):
    name: str
    value: str = Field(alias="_required")
    at: Optional[Position] = None
    unlocked: Optional[bool] = None
    layer: Optional[str] = None
    uuid: Optional[str] = None
    effects: Optional[Effects] = None


class NetRef(BaseListModel):
    code: int
    name: str


class Pad(BaseModel):
    number: str
    pad_type: str
    shape: str
    at: Optional[Position] = None
    size: Optional[Size] = None
    drill: Optional[float] = None
    layers: Optional[List[str]] = None
    remove_unused_layers: Optional[bool] = None
    net: Optional[NetRef] = None
    uuid: Optional[str] = None

    @model_validator(mode="before")
    @classmethod
    def convert(cls, data: Any) -> Any:
        name = list(data.keys())[0]
        content = data[name]
        content.update({"number": name})
        content.update(
            {"pad_type": content["_requireds"][0], "shape": content["_requireds"][1]}
        )
        return content


class Footprint(NamedModel):
    name: str
    layer: Optional[str] = None
    uuid: Optional[str] = None
    at: Optional[Position] = None
    properties: List[Property] = []
    fp_texts: List[FpText] = []
    pads: List[Pad] = []
    embedded_fonts: Optional[bool] = None


class Pcb(BaseModel):
    version: int
    generator: str
    generator_version: Optional[str] = None
    general: Optional[General] = None
    paper: Optional[str] = None
    layers: List[Layer] = []
    setup: Optional[Setup] = None
    properties: List[Property] = []
    nets: List[Net] = []
    footprints: List[Footprint] = []
    embedded_fonts: Optional[bool] = None
