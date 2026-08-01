from __future__ import annotations

import argparse
from pathlib import Path, PurePosixPath
import re
import tarfile
import zipfile


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _project_field(name: str) -> str:
    metadata = (PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    match = re.search(rf'^{re.escape(name)} = "([^"]+)"$', metadata, re.MULTILINE)
    if match is None:
        raise ValueError(f"could not read {name!r} from pyproject.toml")
    return match.group(1)


EXPECTED_NAME = _project_field("name")
EXPECTED_VERSION = _project_field("version")
EXPECTED_PYTHON = _project_field("requires-python")
WHEEL_ROOTS = {"pykicad"}
SDIST_ROOTS = {
    "CHANGELOG.md",
    "LICENSE",
    "MANIFEST.in",
    "PKG-INFO",
    "README.md",
    "RELEASING.md",
    "pykicad",
    "pyproject.toml",
    "scripts",
    "setup.cfg",
    "testdata",
    "tests",
}


def _wheel_metadata_name(names: list[str]) -> str:
    metadata = [name for name in names if name.endswith(".dist-info/METADATA")]
    if len(metadata) != 1:
        raise ValueError(f"expected one wheel METADATA file, found {len(metadata)}")
    return metadata[0]


def check_wheel(path: Path) -> None:
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        unexpected = sorted(
            name
            for name in names
            if PurePosixPath(name).parts
            and not (
                PurePosixPath(name).parts[0] in WHEEL_ROOTS
                or PurePosixPath(name).parts[0].endswith(".dist-info")
            )
        )
        if unexpected:
            raise ValueError(f"unexpected wheel members: {unexpected}")

        required = {
            "pykicad/__init__.py",
            "pykicad/py.typed",
            "pykicad/skills/pykicad-cli/SKILL.md",
            "pykicad/skills/pykicad-cli/agents/openai.yaml",
            "pykicad/skills/pykicad-cli/references/schema.md",
            "pykicad/skills/pykicad-cli/references/pykicad-document-v1.schema.json",
        }
        missing = sorted(required.difference(names))
        if missing:
            raise ValueError(f"missing wheel members: {missing}")

        metadata = archive.read(_wheel_metadata_name(names)).decode("utf-8")
        expected_fields = {
            f"Name: {EXPECTED_NAME}",
            f"Version: {EXPECTED_VERSION}",
            f"Requires-Python: {EXPECTED_PYTHON}",
        }
        for field in expected_fields:
            if field not in metadata:
                raise ValueError(f"wheel metadata is missing {field!r}")

        entry_points = [
            name for name in names if name.endswith(".dist-info/entry_points.txt")
        ]
        if len(entry_points) != 1:
            raise ValueError(f"expected one wheel entry_points.txt, found {len(entry_points)}")
        entry_point_text = archive.read(entry_points[0]).decode("utf-8")
        if "pykicad = pykicad.cli:main" not in entry_point_text:
            raise ValueError("wheel metadata is missing the pykicad console entry point")


def check_sdist(path: Path) -> None:
    with tarfile.open(path, "r:gz") as archive:
        names = [PurePosixPath(name) for name in archive.getnames()]

    roots = {name.parts[0] for name in names if name.parts}
    if len(roots) != 1:
        raise ValueError(f"expected one sdist root, found {sorted(roots)}")
    root = next(iter(roots))
    members = {
        name.parts[1]
        for name in names
        if len(name.parts) > 1 and name.parts[0] == root
    }
    unexpected = sorted(
        member
        for member in members
        if member not in SDIST_ROOTS and not member.endswith(".egg-info")
    )
    if unexpected:
        raise ValueError(f"unexpected sdist members: {unexpected}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Audit built distribution contents.")
    parser.add_argument("artifacts", nargs="+", type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    wheels = [path for path in args.artifacts if path.suffix == ".whl"]
    sdists = [path for path in args.artifacts if path.name.endswith(".tar.gz")]
    if len(wheels) != 1 or len(sdists) != 1:
        raise ValueError("expected exactly one wheel and one .tar.gz source archive")
    check_wheel(wheels[0])
    check_sdist(sdists[0])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
