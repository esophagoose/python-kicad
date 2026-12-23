"""Public API for the python-kicad distribution."""

from importlib.metadata import PackageNotFoundError, version

from .builders import BoardSide, FootprintBuilder, PcbBuilder, text_effects
from .document import KicadDocument
from .io import read_from_file, read_from_string, write_to_file, write_to_string
from .models.design_rules import DesignRules
from .models.netlist import Netlist
from .models.pcb import Footprint, Pcb
from .models.schematic import Schematic
from .exporters import export_json_data, inspect_document

try:
    __version__ = version("python-kicad")
except PackageNotFoundError:
    __version__ = "0+unknown"

__all__ = [
    "Netlist",
    "BoardSide",
    "DesignRules",
    "Footprint",
    "FootprintBuilder",
    "KicadDocument",
    "Pcb",
    "PcbBuilder",
    "Schematic",
    "__version__",
    "export_json_data",
    "inspect_document",
    "read_from_file",
    "read_from_string",
    "text_effects",
    "write_to_file",
    "write_to_string",
]
