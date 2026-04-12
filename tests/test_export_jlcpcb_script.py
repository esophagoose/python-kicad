from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys

from pykicad.models.pcb import Pcb


SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "export_jlcpcb.py"
SPEC = spec_from_file_location("export_jlcpcb", SCRIPT_PATH)
EXPORT_JLCPCB = module_from_spec(SPEC)
assert SPEC is not None and SPEC.loader is not None
sys.modules[SPEC.name] = EXPORT_JLCPCB
SPEC.loader.exec_module(EXPORT_JLCPCB)


def _footprint(
    reference: str,
    value: str,
    layer: str,
    at: list[float],
    footprint_name: str,
    *,
    properties: list[tuple[str, str]] | None = None,
    **extra,
) -> dict:
    return {
        "name": footprint_name,
        "layer": layer,
        "at": at,
        "fp_texts": [
            {"name": "reference", "value": reference},
            {"name": "value", "value": value},
        ],
        "properties": [
            {"name": name, "value": property_value}
            for name, property_value in (properties or [])
        ],
        **extra,
    }


class TestExportJlcpcbScript:
    def test_bom_groups_by_comment_footprint_and_part_number(self):
        pcb = Pcb.model_validate(
            {
                "version": 20240101,
                "generator": "pcbnew",
                "footprints": [
                    _footprint(
                        "R10",
                        "10k",
                        "F.Cu",
                        [10, 20, 90],
                        "Resistor_SMD:R_0603_1608Metric",
                        properties=[("JLCPCB Part #", "C25804")],
                    ),
                    _footprint(
                        "R2",
                        "10k",
                        "F.Cu",
                        [11, 21, 180],
                        "Resistor_SMD:R_0603_1608Metric",
                        properties=[("JLCPCB Part #", "C25804")],
                    ),
                    _footprint(
                        "C1",
                        "100nF",
                        "B.Cu",
                        [-4.5, 7.25, 270],
                        "Capacitor_SMD:C_0603_1608Metric",
                        properties=[("LCSC", "C14663")],
                    ),
                    _footprint(
                        "D1",
                        "LED",
                        "F.Cu",
                        [1, 2, 3],
                        "LED_SMD:LED_0603_1608Metric",
                    ),
                    _footprint(
                        "R99",
                        "10k",
                        "F.Cu",
                        [1, 2, 3],
                        "Resistor_SMD:R_0603_1608Metric",
                        properties=[("JLCPCB Part #", "C25804"), ("DNP", "yes")],
                    ),
                ],
            }
        )

        assert EXPORT_JLCPCB.bom_csv_rows(pcb) == [
            ["Comment", "Designator", "Footprint", "JLCPCB Part #"],
            ["100nF", "C1", "C_0603_1608Metric", "C14663"],
            ["10k", "R2,R10", "R_0603_1608Metric", "C25804"],
        ]

    def test_cpl_exports_all_placeable_components_on_top_and_bottom(self):
        pcb = Pcb.model_validate(
            {
                "version": 20240101,
                "generator": "pcbnew",
                "footprints": [
                    _footprint(
                        "R2",
                        "10k",
                        "F.Cu",
                        [11, 21, 180],
                        "Resistor_SMD:R_0603_1608Metric",
                    ),
                    _footprint(
                        "C1",
                        "100nF",
                        "B.Cu",
                        [-4.5, 7.25, 270],
                        "Capacitor_SMD:C_0603_1608Metric",
                    ),
                    _footprint(
                        "MH1",
                        "MountingHole",
                        "Edge.Cuts",
                        [0, 0, 0],
                        "Mechanical:MountingHole_3.2mm",
                    ),
                    _footprint(
                        "TP1",
                        "TP",
                        "F.Cu",
                        [3.5, -1.25, 0],
                        "TestPoint:TestPoint_Pad_D1.0mm",
                        exclude_from_pos_files=True,
                    ),
                ],
            }
        )

        assert EXPORT_JLCPCB.placement_csv_rows(pcb) == [
            ["Designator", "Mid X", "Mid Y", "Layer", "Rotation"],
            ["C1", "-4.5", "7.25", "bottom", "270"],
            ["R2", "11", "21", "top", "180"],
        ]

    def test_export_writes_expected_csv_files(self, tmp_path: Path):
        board_path = tmp_path / "board.kicad_pcb"
        board_path.write_text(
            """
(kicad_pcb
  (version 20240101)
  (generator "pcbnew")
  (footprint "Resistor_SMD:R_0603_1608Metric"
    (layer "F.Cu")
    (at 1 2 90)
    (property "JLCPCB Part #" "C25804")
    (fp_text reference "R1" (at 0 0 0) (layer "F.SilkS"))
    (fp_text value "10k" (at 0 0 0) (layer "F.Fab"))
  )
  (footprint "Capacitor_SMD:C_0603_1608Metric"
    (layer "B.Cu")
    (at -4.5 7.25 180)
    (property "LCSC" "C14663")
    (fp_text reference "C1" (at 0 0 0) (layer "B.SilkS"))
    (fp_text value "100nF" (at 0 0 0) (layer "B.Fab"))
  )
)
""".strip()
        )

        bom_path, cpl_path = EXPORT_JLCPCB.export_jlcpcb(board_path, output_dir=tmp_path / "out")

        assert bom_path.read_text() == (
            "Comment,Designator,Footprint,JLCPCB Part #\n"
            "100nF,C1,C_0603_1608Metric,C14663\n"
            "10k,R1,R_0603_1608Metric,C25804\n"
        )
        assert cpl_path.read_text() == (
            "Designator,Mid X,Mid Y,Layer,Rotation\n"
            "C1,-4.5,7.25,bottom,180\n"
            "R1,1,2,top,90\n"
        )
