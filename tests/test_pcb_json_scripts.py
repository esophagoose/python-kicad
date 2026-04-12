from __future__ import annotations

import json
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys

from pykicad.parser.kicad_sexp import read_in_pcb_from_kicad_pcb, read_sexp_from_file
from tests._pcb_examples import copy_stm32f4_rev2_pcb


def _load_script(module_name: str, script_name: str):
    script_path = Path(__file__).resolve().parents[1] / "scripts" / script_name
    spec = spec_from_file_location(module_name, script_path)
    module = module_from_spec(spec)
    assert spec is not None and spec.loader is not None
    sys.modules[SPEC_NAME := spec.name] = module
    spec.loader.exec_module(module)
    return module


PCB_TO_JSON = _load_script("kicad_pcb_to_json", "kicad_pcb_to_json.py")
JSON_TO_PCB = _load_script("json_to_kicad_pcb", "json_to_kicad_pcb.py")


class TestPcbJsonScripts:
    def test_kicad_pcb_to_json_writes_parsed_structure(self, tmp_path: Path):
        board_path = copy_stm32f4_rev2_pcb(tmp_path)

        exit_code = PCB_TO_JSON.main([str(board_path)])

        assert exit_code == 0
        payload = json.loads(board_path.with_suffix(".json").read_text(encoding="utf-8"))
        assert payload["kicad_pcb"]["version"] == 20260206
        assert payload["kicad_pcb"]["generator_version"] == "10.0"
        assert len(payload["kicad_pcb"]["footprints"]) == 54
        assert len(payload["kicad_pcb"]["gr_texts"]) == 16

    def test_json_to_kicad_pcb_recreates_parseable_board(self, tmp_path: Path):
        board_path = copy_stm32f4_rev2_pcb(tmp_path)
        original = read_in_pcb_from_kicad_pcb(str(board_path))
        json_path = tmp_path / "board.json"
        json_path.write_text(
            json.dumps(read_sexp_from_file(str(board_path)), indent=2, sort_keys=True),
            encoding="utf-8",
        )

        output_path = tmp_path / "roundtrip.kicad_pcb"
        exit_code = JSON_TO_PCB.main([str(json_path), "--output", str(output_path)])

        assert exit_code == 0
        recreated = read_in_pcb_from_kicad_pcb(str(output_path))

        assert recreated.version == original.version
        assert recreated.generator_version == original.generator_version
        assert len(recreated.footprints) == len(original.footprints)
        assert len(recreated.tracks) == len(original.tracks)
        assert [zone.net_name for zone in recreated.zones] == [zone.net_name for zone in original.zones]
