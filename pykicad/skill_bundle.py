from __future__ import annotations

from importlib.resources import files
from pathlib import Path
from typing import Any


BUNDLED_SKILL_NAME = "pykicad-cli"


def _copy_resource_tree(source: Any, destination: Path) -> None:
    destination.mkdir()
    for child in source.iterdir():
        target = destination / child.name
        if child.is_dir():
            _copy_resource_tree(child, target)
        else:
            target.write_bytes(child.read_bytes())


def copy_bundled_skill(destination: str | Path) -> Path:
    """Copy the bundled PyKiCad skill into a project skill parent directory."""
    destination_parent = Path(destination)
    target = destination_parent / BUNDLED_SKILL_NAME
    if target.exists():
        raise FileExistsError(f"Skill destination already exists: {target}")

    destination_parent.mkdir(parents=True, exist_ok=True)
    source = files("pykicad").joinpath("skills", BUNDLED_SKILL_NAME)
    _copy_resource_tree(source, target)
    return target
