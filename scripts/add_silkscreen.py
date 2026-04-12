from __future__ import annotations

import argparse
import uuid
from pathlib import Path

from simp_sexp import Sexp


DEFAULT_TEXT_SIZE = 1.0
DEFAULT_TEXT_THICKNESS = 0.15
SILK_LAYERS = {
    "top": "F.SilkS",
    "bottom": "B.SilkS",
    "f.silks": "F.SilkS",
    "b.silks": "B.SilkS",
}


def _quoted(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _normalize_layer(layer: str) -> str:
    normalized = layer.strip()
    resolved = SILK_LAYERS.get(normalized.lower(), normalized)
    if resolved not in {"F.SilkS", "B.SilkS"}:
        raise ValueError(
            f"Unsupported silkscreen layer {layer!r}. Use top, bottom, F.SilkS, or B.SilkS."
        )
    return resolved


def _graphic_text(text: str, x: float, y: float, layer: str) -> Sexp:
    return Sexp(
        [
            "gr_text",
            _quoted(text),
            ["at", x, y],
            ["layer", _quoted(layer)],
            [
                "effects",
                [
                    "font",
                    ["size", DEFAULT_TEXT_SIZE, DEFAULT_TEXT_SIZE],
                    ["thickness", DEFAULT_TEXT_THICKNESS],
                ],
            ],
            ["tstamp", _quoted(str(uuid.uuid4()))],
        ]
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
    sexp = Sexp(board_path.read_text(encoding="utf-8"))
    if not sexp or sexp[0] != "kicad_pcb":
        raise ValueError(f"{board_path} is not a KiCad PCB file.")

    sexp.append(_graphic_text(text=text, x=x, y=y, layer=_normalize_layer(layer)))
    target_path.write_text(sexp.to_str() + "\n", encoding="utf-8")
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
