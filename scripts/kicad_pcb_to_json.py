from __future__ import annotations

import argparse

from scripts.pcb_json import pcb_to_json_file


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Convert a KiCad .kicad_pcb file into JSON using pykicad's parsed structure."
    )
    parser.add_argument("board", help="Path to the .kicad_pcb file.")
    parser.add_argument(
        "-o",
        "--output",
        help="Optional output path. Defaults to the input path with a .json suffix.",
    )
    parser.add_argument(
        "--indent",
        type=int,
        default=2,
        help="JSON indentation level. Defaults to 2.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    pcb_to_json_file(args.board, output=args.output, indent=args.indent)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
