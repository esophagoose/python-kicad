from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from pykicad import inspect_document, read_from_file
from pykicad.cli import main as cli_main


def summarize(path: str | Path) -> dict[str, Any]:
    return inspect_document(read_from_file(path))


def main(argv: list[str] | None = None) -> int:
    return cli_main(["inspect", *(sys.argv[1:] if argv is None else argv)])


if __name__ == "__main__":
    raise SystemExit(main())
