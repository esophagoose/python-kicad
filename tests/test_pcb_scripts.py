from __future__ import annotations

import json
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys

from pykicad.parser.sexp import parse_sexp
from tests._pcb_examples import copy_stm32f4_rev2_pcb


def _load_script(module_name: str, script_name: str):
    script_path = Path(__file__).resolve().parents[1] / "scripts" / script_name
    spec = spec_from_file_location(module_name, script_path)
    module = module_from_spec(spec)
    assert spec is not None and spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


ADD_SILKSCREEN = _load_script("add_silkscreen", "add_silkscreen.py")
FILTER = _load_script("filter_script", "filter.py")


class TestAddSilkscreenScript:
    def test_add_silkscreen_writes_board_graphic_text(self, tmp_path: Path):
        board_path = copy_stm32f4_rev2_pcb(tmp_path)
        original = board_path.read_text(encoding="utf-8")
        before = parse_sexp(original)
        before_gr_texts = sum(1 for item in before if isinstance(item, list) and item and item[0] == "gr_text")

        output_path = ADD_SILKSCREEN.add_silkscreen(
            board=board_path,
            text="HELLO",
            x=12.5,
            y=-3.0,
            layer="bottom",
        )

        assert output_path == board_path
        updated = board_path.read_text(encoding="utf-8")
        after = parse_sexp(updated)
        after_gr_texts = sum(1 for item in after if isinstance(item, list) and item and item[0] == "gr_text")
        added = after[-1]

        root_close = original.rfind(")")
        assert updated.startswith(original[:root_close])
        assert updated.endswith(original[root_close:])
        assert after_gr_texts == before_gr_texts + 1
        assert added[0] == "gr_text"
        assert added[1] == "HELLO"
        assert added[2] == ["at", 12.5, -3.0]
        assert added[3] == ["layer", "B.SilkS"]

    def test_add_silkscreen_preserves_crlf_line_endings(self, tmp_path: Path):
        board_path = tmp_path / "board.kicad_pcb"
        original = b"(kicad_pcb\r\n  (version 20240101)\r\n)\r\n"
        board_path.write_bytes(original)

        ADD_SILKSCREEN.add_silkscreen(
            board=board_path,
            text="CRLF",
            x=0,
            y=0,
        )

        updated = board_path.read_bytes()
        assert updated.startswith(original[: original.rfind(b")")])
        assert updated.endswith(b")\r\n")
        assert b"\n" not in updated.replace(b"\r\n", b"")
        assert parse_sexp(updated.decode("utf-8"))[-1][1] == "CRLF"


class TestFilterScript:
    def test_filter_footprints_matches_reference_layer_and_value(self, tmp_path: Path, capsys):
        board_path = copy_stm32f4_rev2_pcb(tmp_path)

        exit_code = FILTER.main(
            [
                str(board_path),
                "footprints",
                "--reference",
                "R1",
                "--layer",
                "F.Cu",
                "--value",
                "100k",
            ]
        )

        assert exit_code == 0
        payload = json.loads(capsys.readouterr().out)
        assert payload == [
            {
                "reference": "R1",
                "value": "100k",
                "name": "Resistor_SMD:R_0603_1608Metric",
                "layer": "F.Cu",
                "position": {"x": 73.5, "y": 70.9625, "angle": -90.0},
                "properties": {
                    "Reference": "R1",
                    "Value": "100k",
                    "Datasheet": "",
                    "Description": "",
                },
            }
        ]

    def test_filter_pads_matches_pad_and_net_and_reports_absolute_position(
        self, tmp_path: Path, capsys
    ):
        board_path = copy_stm32f4_rev2_pcb(tmp_path)

        exit_code = FILTER.main(
            [
                str(board_path),
                "pads",
                "--reference",
                "R1",
                "--pad-number",
                "1",
                "--net",
                "BUCK_IN",
            ]
        )

        assert exit_code == 0
        payload = json.loads(capsys.readouterr().out)
        assert len(payload) == 1
        assert payload[0]["footprint_reference"] == "R1"
        assert payload[0]["number"] == "1"
        assert payload[0]["pad_type"] == "smd"
        assert payload[0]["shape"] == "roundrect"
        assert payload[0]["net"] == {"code": None, "name": "BUCK_IN"}
        assert payload[0]["absolute_position"] == {"angle": 180.0, "x": 73.5, "y": 71.75}

    def test_filter_pads_accepts_explicit_pad_type_values(self, tmp_path: Path, capsys):
        board_path = copy_stm32f4_rev2_pcb(tmp_path)

        exit_code = FILTER.main(
            [
                str(board_path),
                "pads",
                "--reference",
                "J5",
                "--pad-type",
                "thru_hole",
                "--net",
                "Net-(J5-Pad6)",
            ]
        )

        assert exit_code == 0
        payload = json.loads(capsys.readouterr().out)
        assert len(payload) == 2
        assert {row["number"] for row in payload} == {"6"}
        assert {row["pad_type"] for row in payload} == {"thru_hole"}
        assert {row["shape"] for row in payload} == {"oval"}
