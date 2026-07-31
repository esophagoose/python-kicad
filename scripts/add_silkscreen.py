from __future__ import annotations

import argparse
import uuid
from pathlib import Path
from typing import Any

from pykicad.parser.sexp import dump_sexp, parse_sexp


DEFAULT_TEXT_SIZE = 1.0
DEFAULT_TEXT_THICKNESS = 0.15
SILK_LAYERS = {
    "top": "F.SilkS",
    "bottom": "B.SilkS",
    "f.silks": "F.SilkS",
    "b.silks": "B.SilkS",
}


def _normalize_layer(layer: str) -> str:
    normalized = layer.strip()
    resolved = SILK_LAYERS.get(normalized.lower(), normalized)
    if resolved not in {"F.SilkS", "B.SilkS"}:
        raise ValueError(
            f"Unsupported silkscreen layer {layer!r}. Use top, bottom, F.SilkS, or B.SilkS."
        )
    return resolved


def _graphic_text(text: str, x: float, y: float, layer: str) -> list[Any]:
    return [
        "gr_text",
        text,
        ["at", x, y],
        ["layer", layer],
        [
            "effects",
            [
                "font",
                ["size", DEFAULT_TEXT_SIZE, DEFAULT_TEXT_SIZE],
                ["thickness", DEFAULT_TEXT_THICKNESS],
            ],
        ],
        ["tstamp", str(uuid.uuid4())],
    ]


def _append_root_item(content: str, item: list[Any]) -> str:
    closing_parenthesis = content.rfind(")")
    if closing_parenthesis < 0:
        raise ValueError("S-expression root has no closing parenthesis.")

    newline = "\r\n" if "\r\n" in content else "\n"
    closing_line_start = content.rfind("\n", 0, closing_parenthesis) + 1
    closing_indent = content[closing_line_start:closing_parenthesis]
    if closing_indent.strip():
        insertion_point = closing_parenthesis
        closing_indent = ""
    else:
        insertion_point = closing_line_start

    rendered = dump_sexp(item)
    item_indent = closing_indent + "  "
    indented = newline.join(f"{item_indent}{line}" for line in rendered.splitlines())
    before_close = content[:insertion_point]
    separator = "" if before_close.endswith(("\n", "\r")) else newline
    return (
        before_close
        + separator
        + indented
        + newline
        + content[insertion_point:]
    )


def add_silkscreen(
    board: str | Path,
    text: str,
    x: float,
    y: float,
    *,
    layer: str = "top",
    output: str | Path | None = None,
) -> Path:
    board_path = Path(board)
    target_path = Path(output) if output is not None else board_path
    with board_path.open("r", encoding="utf-8", newline="") as board_file:
        content = board_file.read()
    sexp = parse_sexp(content)
    if not sexp or sexp[0] != "kicad_pcb":
        raise ValueError(f"{board_path} is not a KiCad PCB file.")

    graphic_text = _graphic_text(text=text, x=x, y=y, layer=_normalize_layer(layer))
    with target_path.open("w", encoding="utf-8", newline="") as target_file:
        target_file.write(_append_root_item(content, graphic_text))
    return target_path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Add a board-level silkscreen text item to a KiCad .kicad_pcb file."
    )
    parser.add_argument("board", help="Path to the .kicad_pcb file to modify.")
    parser.add_argument("text", help="Text to place on silkscreen.")
    parser.add_argument("x", type=float, help="X coordinate in millimeters.")
    parser.add_argument("y", type=float, help="Y coordinate in millimeters.")
    parser.add_argument(
        "--layer",
        default="top",
        help="Silkscreen side: top, bottom, F.SilkS, or B.SilkS. Defaults to top.",
    )
    parser.add_argument(
        "-o",
        "--output",
        help="Optional output path. Defaults to modifying the input board in place.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    add_silkscreen(
        board=args.board,
        text=args.text,
        x=args.x,
        y=args.y,
        layer=args.layer,
        output=args.output,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
