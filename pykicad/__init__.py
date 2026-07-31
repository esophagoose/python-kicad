"""Public API for the python-kicad distribution."""

from importlib.metadata import PackageNotFoundError, version

from .models.netlist import Netlist
from .models.pcb import Pcb
from .models.schematic import Schematic
from .parser.declarative import (
    read_from_file,
    read_from_string,
    write_to_file,
    write_to_string,
)

try:
    __version__ = version("python-kicad")
except PackageNotFoundError:
    __version__ = "0+unknown"

__all__ = [
    "Netlist",
    "Pcb",
    "Schematic",
    "__version__",
    "read_from_file",
    "read_from_string",
    "write_to_file",
    "write_to_string",
]
