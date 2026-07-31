from __future__ import annotations

import argparse
from pathlib import Path
import sys

from pykicad.bom import to_bom_csv, write_bom_csv
from pykicad.models.pcb import Pcb
from pykicad.parser.declarative import read_from_file


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Export a grouped BOM from a KiCad .kicad_pcb file."
    )
    parser.add_argument("board", help="Path to the .kicad_pcb file.")
    parser.add_argument(
        "-o",
        "--output",
        help="Optional CSV output path. If omitted, the BOM is printed to stdout.",
    )
    return parser


def export_bom(
    board: str | Path,
    *,
    output: str | Path | None = None,
) -> str | Path:
    pcb = read_from_file(str(board))
    if output is None:
        return to_bom_csv(pcb)
    return write_bom_csv(pcb, output)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    result = export_bom(args.board, output=args.output)
    if args.output is None:
        sys.stdout.write(str(result))
    else:
        print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
