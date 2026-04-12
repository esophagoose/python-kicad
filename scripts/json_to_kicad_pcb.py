from __future__ import annotations

import argparse

from scripts.pcb_json import json_to_pcb_file


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Convert JSON in pykicad's parsed board format back into a KiCad .kicad_pcb file."
    )
    parser.add_argument("json_file", help="Path to the JSON file.")
    parser.add_argument(
        "-o",
        "--output",
        help="Optional output path. Defaults to the input path with a .kicad_pcb suffix.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    json_to_pcb_file(args.json_file, output=args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
