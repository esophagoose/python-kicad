from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from pykicad import Netlist, Pcb, Schematic, read_from_file


def summarize(path: str | Path) -> dict[str, Any]:
    document = read_from_file(path).model
    summary: dict[str, Any] = {
        "document_type": type(document).__name__,
        "version": document.version,
    }

    if isinstance(document, Pcb):
        summary.update(
            {
                "generator": document.generator,
                "generator_version": document.generator_version,
                "layers": len(document.layers),
                "footprints": len(document.footprint),
                "tracks": len(document.track),
                "zones": len(document.zone),
            }
        )
    elif isinstance(document, Schematic):
        summary.update(
            {
                "generator": document.generator,
                "generator_version": document.generator_version,
                "library_symbols": len(document.lib_symbols),
                "symbols": len(document.symbols),
                "wires": len(document.wires),
                "labels": len(document.labels),
            }
        )
    elif isinstance(document, Netlist):
        summary.update(
            {
                "components": len(document.components),
                "libraries": (
                    len(document.libraries)
                    if isinstance(document.libraries, list)
                    else 1
                ),
                "nets": len(document.nets),
            }
        )

    return summary


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Parse a KiCad document and print a short JSON summary."
    )
    parser.add_argument("path", type=Path, help="KiCad document to inspect.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    print(json.dumps(summarize(args.path), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
