from __future__ import annotations

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys


def _load_script(module_name: str, script_name: str):
    script_path = Path(__file__).resolve().parents[1] / "scripts" / script_name
    spec = spec_from_file_location(module_name, script_path)
    module = module_from_spec(spec)
    assert spec is not None and spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


EXPORT_BOM = _load_script("export_bom_script", "export_bom.py")


BOARD_TEXT = """
(kicad_pcb
  (version 20240101)
  (generator "pcbnew")
  (footprint "Resistor_SMD:R_0603_1608Metric"
    (layer "F.Cu")
    (at 10 20 90)
    (property "Manufacturer" "Yageo")
    (property "Value" "10k")
    (property "MPN" "RES-0603-10K")
    (property "LCSC" "C25804")
    (fp_text reference "R1" (at 0 0 0) (layer "F.SilkS"))
    (fp_text value "10k" (at 0 0 0) (layer "F.Fab"))
  )
  (footprint "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical"
    (layer "B.Cu")
    (at 5 6 0)
    (property "Manufacturer" "Header Co")
    (property "MPN" "HDR-001")
    (fp_text reference "J1" (at 0 0 0) (layer "B.SilkS"))
    (fp_text value "Conn_01x02" (at 0 0 0) (layer "B.Fab"))
  )
)
""".strip()


class TestExportBomScript:
    def test_export_bom_prints_csv_to_console_by_default(self, tmp_path: Path, capsys):
        board_path = tmp_path / "board.kicad_pcb"
        board_path.write_text(BOARD_TEXT, encoding="utf-8")

        exit_code = EXPORT_BOM.main([str(board_path)])

        assert exit_code == 0
        assert capsys.readouterr().out == (
            "Manufacturer,Manufacturer Part Number,Footprint,References,Quantity\n"
            "Header Co,HDR-001,Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical,J1,1\n"
            "Yageo,RES-0603-10K,10k,R1,1\n"
        )

    def test_export_bom_writes_csv_file_when_output_is_provided(self, tmp_path: Path, capsys):
        board_path = tmp_path / "board.kicad_pcb"
        board_path.write_text(BOARD_TEXT, encoding="utf-8")
        output_path = tmp_path / "board-bom.csv"

        exit_code = EXPORT_BOM.main([str(board_path), "--output", str(output_path)])

        assert exit_code == 0
        assert capsys.readouterr().out == f"{output_path}\n"
        assert output_path.read_text(encoding="utf-8") == (
            "Manufacturer,Manufacturer Part Number,Footprint,References,Quantity\n"
            "Header Co,HDR-001,Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical,J1,1\n"
            "Yageo,RES-0603-10K,10k,R1,1\n"
        )
