from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

from pykicad import export_json_data, inspect_document, read_from_file, read_from_string
from pykicad.cli import main
from pykicad.models.pcb import Footprint, Hatch, HatchStyle, Pcb, Zone
from tests.test_declarative_parser import NETLIST_TEXT


PCB_TEXT = """
(kicad_pcb
  (version 20240101)
  (generator pcbnew)
  (generator_version 8.0)
  (net 1 "GND")
  (mystery_root 7 (flag yes))
  (footprint "Test:Part"
    (layer "B.Cu")
    (at 10 20 90)
    (property "Reference" "U1")
    (property "Value" "MCU")
    (mystery_fp (enabled yes))
    (pad "1" smd rect
      (at 2 3 15)
      (size 1 1)
      (layers "B.Cu" "B.Mask" "B.Paste")
      (net 1 "GND")
    )
  )
  (segment
    (start 7 22)
    (end 7 24)
    (width 0.25)
    (layer "B.Cu")
    (net 1)
  )
)
""".strip()


FOOTPRINT_TEXT = """
(footprint "Test:Standalone"
  (layer "F.Cu")
  (property "Reference" "REF**")
  (property "Value" "Standalone")
  (pad "1" smd rect
    (at 2 3 15)
    (size 1 1)
    (layers "F.Cu" "F.Mask" "F.Paste")
  )
)
""".strip()


def _assert_no_null_fields(value) -> None:
    if isinstance(value, dict):
        assert all(item is not None for item in value.values())
        for item in value.values():
            _assert_no_null_fields(item)
    elif isinstance(value, list):
        for item in value:
            _assert_no_null_fields(item)


def test_export_json_data_normalizes_and_enriches_pcb() -> None:
    parsed = read_from_string(PCB_TEXT)
    assert isinstance(parsed.model, Pcb)
    board = parsed.model
    board.zone.append(
        Zone(
            net=1,
            net_name="GND",
            hatch=Hatch(style=HatchStyle.EDGE, pitch=0.5),
        )
    )

    payload = export_json_data(parsed)

    assert payload["schema"] == "pykicad.document"
    assert payload["schema_version"] == 1
    assert payload["document_type"] == "pcb"
    document = payload["document"]
    assert "footprints" in document
    assert "footprint" not in document
    assert document["nets"] == [{"code": 1, "name": "GND"}]
    assert document["extensions"]["mystery_root"] == {
        "arguments": [7],
        "flag": "yes",
    }

    footprint = document["footprints"][0]
    assert footprint["reference"] == "U1"
    assert footprint["value"] == "MCU"
    assert footprint["position"] == {
        "x": 10.0,
        "y": 20.0,
        "angle": 90.0,
        "unlocked": False,
    }
    assert footprint["extensions"]["mystery_fp"] == {"enabled": "yes"}

    pad = footprint["pads"][0]
    assert pad["position"] == {
        "x": 2.0,
        "y": 3.0,
        "angle": 15.0,
        "unlocked": False,
    }
    assert pad["absolute_position"]["x"] == 7.0
    assert pad["absolute_position"]["y"] == 22.0
    assert pad["absolute_position"]["angle"] == 105.0
    assert pad["net"] == {"code": 1, "name": "GND"}
    assert document["tracks"][0]["net"] == {"code": 1, "name": "GND"}
    assert document["zones"][0]["net"] == {"code": 1, "name": "GND"}
    assert "net_name" not in document["zones"][0]
    _assert_no_null_fields(payload)


def test_export_json_data_enriches_schematic_symbols() -> None:
    schematic = read_from_file("testdata/sample.kicad_sch")

    document = export_json_data(schematic)["document"]

    assert "library_symbols" in document
    assert "lib_symbols" not in document
    symbol = document["symbols"][0]
    assert symbol["reference"] == "R1"
    assert symbol["value"] == "10k"
    assert symbol["footprint"] == "Resistor_SMD:R_0805_2012Metric"
    assert symbol["position"] == {"x": 100.0, "y": 90.0}
    assert symbol["extensions"]["pin"][0] == {
        "arguments": ["1"],
        "uuid": "a0123456-a012-a012-a012-a01234567890",
    }


def test_export_json_data_normalizes_netlist_names() -> None:
    netlist = read_from_string(NETLIST_TEXT)

    payload = export_json_data(netlist)

    assert payload["document_type"] == "netlist"
    document = payload["document"]
    assert "library_parts" in document
    assert "libparts" not in document
    assert document["components"][0]["reference"] == "R1"
    assert document["components"][0]["properties"] == {}
    assert document["nets"][0]["class"] == "Default"
    assert isinstance(document["libraries"], list)
    assert document["libraries"][0]["logical"] == "Device"


def test_export_json_data_supports_standalone_footprints() -> None:
    parsed = read_from_string(FOOTPRINT_TEXT)
    assert isinstance(parsed.model, Footprint)

    payload = export_json_data(parsed)
    summary = inspect_document(parsed)

    assert payload["document_type"] == "footprint"
    assert payload["document"]["reference"] == "REF**"
    assert payload["document"]["value"] == "Standalone"
    assert "absolute_position" not in payload["document"]["pads"][0]
    assert summary == {
        "schema": "pykicad.inspect",
        "schema_version": 1,
        "document_type": "footprint",
        "summary": {
            "name": "Test:Standalone",
            "layer": "F.Cu",
            "counts": {"properties": 2, "texts": 0, "graphics": 0, "pads": 1},
        },
    }


def test_inspect_document_reports_type_specific_counts() -> None:
    board_summary = inspect_document(read_from_string(PCB_TEXT))
    schematic_summary = inspect_document(read_from_file("testdata/sample.kicad_sch"))
    netlist_summary = inspect_document(read_from_string(NETLIST_TEXT))

    assert board_summary == {
        "schema": "pykicad.inspect",
        "schema_version": 1,
        "document_type": "pcb",
        "summary": {
            "version": 20240101,
            "generator": "pcbnew",
            "generator_version": "8.0",
            "counts": {
                "layers": 0,
                "nets": 1,
                "footprints": 1,
                "pads": 1,
                "graphics": 0,
                "tracks": 1,
                "segments": 1,
                "vias": 0,
                "arcs": 0,
                "zones": 0,
                "groups": 0,
            },
        },
    }
    assert schematic_summary["summary"]["counts"]["symbols"] == 2
    assert schematic_summary["summary"]["counts"]["global_labels"] == 2
    assert netlist_summary["summary"]["counts"] == {
        "components": 1,
        "library_parts": 1,
        "libraries": 1,
        "nets": 1,
        "nodes": 1,
    }


def test_cli_reads_path_and_prints_pretty_json(capsys) -> None:
    exit_code = main(["inspect", "testdata/sample.kicad_sch"])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert captured.err == ""
    assert captured.out.startswith("{\n  ")
    assert json.loads(captured.out)["document_type"] == "schematic"


def test_cli_reads_stdin_and_prints_compact_json(monkeypatch, capsys) -> None:
    from io import StringIO

    monkeypatch.setattr(sys, "stdin", StringIO(PCB_TEXT))

    exit_code = main(["json", "-", "--compact"])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert captured.err == ""
    assert "\n" not in captured.out.rstrip("\n")
    assert json.loads(captured.out)["document"]["footprints"][0]["reference"] == "U1"


def test_cli_reports_parse_errors_without_a_traceback(tmp_path: Path, capsys) -> None:
    invalid_path = tmp_path / "invalid.kicad_pcb"
    invalid_path.write_text("not an s-expression", encoding="utf-8")

    exit_code = main(["json", str(invalid_path)])

    captured = capsys.readouterr()
    assert exit_code == 1
    assert captured.out == ""
    assert captured.err.startswith("pykicad: error:")
    assert "Traceback" not in captured.err


def test_cli_reports_missing_files_without_a_traceback(tmp_path: Path, capsys) -> None:
    missing_path = tmp_path / "missing.kicad_pcb"

    exit_code = main(["inspect", str(missing_path)])

    captured = capsys.readouterr()
    assert exit_code == 1
    assert captured.out == ""
    assert captured.err.startswith("pykicad: error:")
    assert "Traceback" not in captured.err


def test_cli_preserves_unicode_in_json(tmp_path: Path, capsys) -> None:
    board_path = tmp_path / "unicode.kicad_pcb"
    board_path.write_text(
        PCB_TEXT.replace('"MCU"', '"µController"'),
        encoding="utf-8",
    )

    exit_code = main(["json", str(board_path), "--compact"])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "µController" in captured.out
    assert "\\u00b5" not in captured.out


def test_cli_handles_a_closed_output_pipe(monkeypatch) -> None:
    class ClosedPipe:
        def write(self, value: str) -> int:
            raise BrokenPipeError

        def close(self) -> None:
            pass

    monkeypatch.setattr(sys, "stdout", ClosedPipe())

    assert main(["inspect", "testdata/sample.kicad_sch"]) == 0


def test_cli_copies_bundled_skill_into_project_directory(
    tmp_path: Path,
    capsys,
) -> None:
    destination = tmp_path / ".agents" / "skills"

    exit_code = main(["skill", "copy", str(destination)])

    captured = capsys.readouterr()
    target = destination / "pykicad-cli"
    assert exit_code == 0
    assert captured.err == ""
    assert captured.out == f"{target}\n"
    assert (target / "SKILL.md").is_file()
    assert (target / "agents" / "openai.yaml").is_file()
    schema_path = target / "references" / "pykicad-document-v1.schema.json"
    assert json.loads(schema_path.read_text(encoding="utf-8"))["$defs"]["pcbDocument"]

    second_exit_code = main(["skill", "copy", str(destination)])
    second_capture = capsys.readouterr()
    assert second_exit_code == 1
    assert second_capture.out == ""
    assert "already exists" in second_capture.err


def test_python_module_invocation_matches_console_behavior() -> None:
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pykicad",
            "inspect",
            "testdata/sample.kicad_sch",
            "--compact",
        ],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0
    assert result.stderr == ""
    assert json.loads(result.stdout)["document_type"] == "schematic"
