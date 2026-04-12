from pathlib import Path

from pykicad.bom import BomRow, bom_csv_rows, bom_rows, footprint_reference, manufacturer_part_number, write_bom_csv
from pykicad.models.pcb import Pcb
from pykicad.parser.kicad_sexp import read_in_pcb_from_kicad_pcb


class TestBomHelpers:
    def test_bom_groups_by_mpn(self, tmp_path):
        pcb = Pcb.model_validate(
            {
                "version": 20240101,
                "generator": "pcbnew",
                "footprints": [
                    {
                        "name": "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical",
                        "descr": "IGNORED-DESCRIPTION",
                        "properties": [
                            {"name": "Reference", "value": "J10"},
                            {"name": "MPN", "value": "HDR-001"},
                        ],
                    },
                    {
                        "name": "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical",
                        "descr": "IGNORED-DESCRIPTION",
                        "properties": [
                            {"name": "Reference", "value": "J2"},
                            {"name": "MPN", "value": "HDR-001"},
                        ],
                    },
                    {
                        "name": "Resistor_SMD:R_0603_1608Metric",
                        "properties": [
                            {"name": "Reference", "value": "R5"},
                            {"name": "MPN", "value": "RES-0603-10K"},
                        ],
                    },
                    {
                        "name": "Resistor_SMD:R_0603_1608Metric",
                        "properties": [
                            {"name": "Reference", "value": "R1"},
                            {"name": "MPN", "value": "RES-0603-10K"},
                        ],
                    },
                    {
                        "name": "Capacitor_SMD:C_0603_1608Metric",
                        "properties": [{"name": "Reference", "value": "C1"}],
                    },
                    {
                        "name": "Mechanical:MountingHole_3.2mm",
                        "properties": [{"name": "Reference", "value": "MH1"}],
                        "exclude_from_bom": True,
                    },
                ],
            }
        )

        assert bom_rows(pcb) == [
            BomRow(
                manufacturer_part_number="HDR-001",
                footprints=("Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical",),
                references=("J2", "J10"),
                quantity=2,
            ),
            BomRow(
                manufacturer_part_number="RES-0603-10K",
                footprints=("Resistor_SMD:R_0603_1608Metric",),
                references=("R1", "R5"),
                quantity=2,
            ),
        ]

        assert bom_csv_rows(pcb) == [
            ["Manufacturer Part Number", "Footprint", "References", "Quantity"],
            ["HDR-001", "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical", "J2,J10", "2"],
            ["RES-0603-10K", "Resistor_SMD:R_0603_1608Metric", "R1,R5", "2"],
        ]

        output_path = write_bom_csv(pcb, tmp_path / "board-bom.csv")
        assert output_path.read_text() == (
            "Manufacturer Part Number,Footprint,References,Quantity\n"
            "HDR-001,Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical,\"J2,J10\",2\n"
            "RES-0603-10K,Resistor_SMD:R_0603_1608Metric,\"R1,R5\",2\n"
        )

    def test_bom_uses_mpn_property_and_skips_missing_mpn(self, tmp_path):
        board = tmp_path / "bom-properties.kicad_pcb"
        board.write_text(
            "\n".join(
                [
                    "(kicad_pcb",
                    "  (version 20240101)",
                    '  (generator "pcbnew")',
                    '  (footprint "Resistor_SMD:R_0603_1608Metric"',
                    '    (descr "IGNORED-DESCRIPTION")',
                    '    (property "Reference" "R1")',
                    '    (property "MPN" "RES-0603-10K")',
                    "  )",
                    '  (footprint "Resistor_SMD:R_0603_1608Metric"',
                    '    (property "Reference" "R2")',
                    '    (property "MPN" "RES-0603-10K")',
                    "  )",
                    '  (footprint "Capacitor_SMD:C_0603_1608Metric"',
                    '    (property "Reference" "C1")',
                    "  )",
                    ")",
                ]
            )
        )

        pcb = read_in_pcb_from_kicad_pcb(str(board))

        assert pcb.footprints[0].description == "IGNORED-DESCRIPTION"
        assert manufacturer_part_number(pcb.footprints[0]) == "RES-0603-10K"
        assert footprint_reference(pcb.footprints[0]) == "R1"
        assert manufacturer_part_number(pcb.footprints[2]) is None

        assert bom_csv_rows(pcb) == [
            ["Manufacturer Part Number", "Footprint", "References", "Quantity"],
            ["RES-0603-10K", "Resistor_SMD:R_0603_1608Metric", "R1,R2", "2"],
        ]
