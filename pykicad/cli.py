from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Sequence

from . import __version__
from .exporters import export_json_data, inspect_document
from .io import read_from_file, read_from_string
from .skill_bundle import copy_bundled_skill


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pykicad",
        description="Inspect KiCad documents as agent-friendly JSON.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    for command, help_text in (
        ("json", "Export a complete semantic JSON document."),
        ("inspect", "Print a compact JSON inventory of a document."),
    ):
        command_parser = subparsers.add_parser(command, help=help_text)
        command_parser.add_argument("input", help="KiCad file path, or '-' for standard input.")
        command_parser.add_argument(
            "--compact",
            action="store_true",
            help="Emit single-line JSON instead of two-space-indented JSON.",
        )

    skill_parser = subparsers.add_parser(
        "skill",
        help="Manage the bundled PyKiCad agent skill.",
    )
    skill_subparsers = skill_parser.add_subparsers(dest="skill_command", required=True)
    copy_parser = skill_subparsers.add_parser(
        "copy",
        help="Copy the bundled skill into a project skill directory.",
    )
    copy_parser.add_argument(
        "destination",
        nargs="?",
        default=".agents/skills",
        help="Parent skill directory (default: .agents/skills).",
    )
    return parser


def _read_document(input_path: str):
    if input_path == "-":
        return read_from_string(sys.stdin.read())
    return read_from_file(Path(input_path))


def _render_json(payload: dict[str, Any], *, compact: bool) -> str:
    if compact:
        return json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2)


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "skill":
            target = copy_bundled_skill(args.destination)
            print(target)
            return 0

        document = _read_document(args.input)
        if args.command == "json":
            payload = export_json_data(document)
        else:
            payload = inspect_document(document)
        print(_render_json(payload, compact=args.compact))
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except OSError:
            pass
        return 0
    except (OSError, UnicodeError, ValueError) as error:
        print(f"pykicad: error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
