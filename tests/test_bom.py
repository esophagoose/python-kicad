from pathlib import Path

from pykicad.bom import (
    BomRow,
    bom_footprint,
    bom_csv_rows,
    bom_rows,
    footprint_reference,
    manufacturer,
    manufacturer_part_number,
    write_bom_csv,
)
from pykicad.models.pcb import Pcb
from pykicad.parser.declarative import read_from_file


class TestBomHelpers:
    def test_bom_groups_by_mpn(self, tmp_path):
        pcb = Pcb.model_validate(
            {
                "version": 20240101,
                "generator": "pcbnew",
                "footprint": [
                    {
                        "name": "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical",
                        "descr": "IGNORED-DESCRIPTION",
                        "property": [
                            {"name": "Reference", "value": "J10"},
                            {"name": "Manufacturer", "value": "Header Co"},
                            {"name": "MPN", "value": "HDR-001"},
                        ],
                    },
                    {
                        "name": "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical",
                        "descr": "IGNORED-DESCRIPTION",
                        "property": [
                            {"name": "Reference", "value": "J2"},
                            {"name": "Manufacturer", "value": "Header Co"},
                            {"name": "MPN", "value": "HDR-001"},
                        ],
                    },
                    {
                        "name": "Resistor_SMD:R_0603_1608Metric",
                        "property": [
                            {"name": "Reference", "value": "R5"},
                            {"name": "MFR", "value": "Resistor Co"},
                            {"name": "Value", "value": "10k"},
                            {"name": "MPN", "value": "RES-0603-10K"},
                        ],
                    },
                    {
                        "name": "Resistor_SMD:R_0603_1608Metric",
                        "property": [
                            {"name": "Reference", "value": "R1"},
                            {"name": "MFG", "value": "Resistor Co"},
                            {"name": "Value", "value": "10k"},
                            {"name": "MPN", "value": "RES-0603-10K"},
                        ],
                    },
                    {
                        "name": "Capacitor_SMD:C_0603_1608Metric",
                        "property": [{"name": "Reference", "value": "C1"}],
                    },
                    {
                        "name": "RES_100Ω",
                        "property": [
                            {"name": "Reference", "value": "R7"},
                            {"name": "Value", "value": "R0603"},
                            {"name": "MPN", "value": ""},
                        ],
                    },
                    {
                        "name": "RES_100Ω",
                        "property": [
                            {"name": "Reference", "value": "R8"},
                            {"name": "Value", "value": "R0603"},
                            {"name": "MPN", "value": "  "},
                        ],
                    },
                    {
                        "name": "RES_22Ω",
                        "property": [
                            {"name": "Reference", "value": "BUCK1_GDRV1_R1"},
                            {"name": "Value", "value": "R0603"},
                            {"name": "MPN", "value": ""},
                        ],
                    },
                    {
                        "name": "CAP_1uF_16V",
                        "property": [
                            {"name": "Reference", "value": "BCK1_C1"},
                            {"name": "Value", "value": "C0603"},
                            {"name": "MPN", "value": ""},
                        ],
                    },
                    {
                        "name": "RES_51mΩ",
                        "property": [
                            {"name": "Reference", "value": "BCK1_RS1"},
                            {"name": "Value", "value": "R1210"},
                            {"name": "MPN", "value": ""},
                        ],
                    },
                    {
                        "name": "Mechanical:MountingHole_3.2mm",
                        "property": [{"name": "Reference", "value": "MH1"}],
                        "exclude_from_bom": True,
                    },
                ],
            }
        )

        assert bom_rows(pcb) == [
            BomRow(
                manufacturer="",
                manufacturer_part_number="CAP_1uF_16V",
                footprints=("C0603",),
                references=("BCK1_C1",),
                quantity=1,
            ),
            BomRow(
                manufacturer="",
                manufacturer_part_number="RES_51mΩ",
                footprints=("R1210",),
                references=("BCK1_RS1",),
                quantity=1,
            ),
            BomRow(
                manufacturer="",
                manufacturer_part_number="RES_22Ω",
                footprints=("R0603",),
                references=("BUCK1_GDRV1_R1",),
                quantity=1,
            ),
            BomRow(
                manufacturer="Header Co",
                manufacturer_part_number="HDR-001",
                footprints=("Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical",),
                references=("J2", "J10"),
                quantity=2,
            ),
            BomRow(
                manufacturer="Resistor Co",
                manufacturer_part_number="RES-0603-10K",
                footprints=("10k",),
                references=("R1", "R5"),
                quantity=2,
            ),
            BomRow(
                manufacturer="",
                manufacturer_part_number="RES_100Ω",
                footprints=("R0603",),
                references=("R7", "R8"),
                quantity=2,
            ),
        ]

        assert bom_csv_rows(pcb) == [
            ["Manufacturer", "Manufacturer Part Number", "Footprint", "References", "Quantity"],
            ["", "CAP_1uF_16V", "C0603", "BCK1_C1", "1"],
            ["", "RES_51mΩ", "R1210", "BCK1_RS1", "1"],
            ["", "RES_22Ω", "R0603", "BUCK1_GDRV1_R1", "1"],
            ["Header Co", "HDR-001", "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical", "J2,J10", "2"],
            ["Resistor Co", "RES-0603-10K", "10k", "R1,R5", "2"],
            ["", "RES_100Ω", "R0603", "R7,R8", "2"],
        ]

        output_path = write_bom_csv(pcb, tmp_path / "board-bom.csv")
        assert output_path.read_text() == (
            "Manufacturer,Manufacturer Part Number,Footprint,References,Quantity\n"
            ",CAP_1uF_16V,C0603,BCK1_C1,1\n"
            ",RES_51mΩ,R1210,BCK1_RS1,1\n"
            ",RES_22Ω,R0603,BUCK1_GDRV1_R1,1\n"
            "Header Co,HDR-001,Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical,\"J2,J10\",2\n"
            "Resistor Co,RES-0603-10K,10k,\"R1,R5\",2\n"
            ",RES_100Ω,R0603,\"R7,R8\",2\n"
        )

    def test_bom_uses_mpn_property_falls_back_to_footprint_for_blank_mpn_and_skips_missing_mpn(self, tmp_path):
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
                    '    (property "Manufacturer" "Yageo")',
                    '    (property "Value" "10k")',
                    '    (property "MPN" "RES-0603-10K")',
                    "  )",
                    '  (footprint "Resistor_SMD:R_0603_1608Metric"',
                    '    (property "Reference" "R2")',
                    '    (property "Manufacturer" "Yageo")',
                    '    (property "Value" "10k")',
                    '    (property "MPN" "RES-0603-10K")',
                    "  )",
                    '  (footprint "Capacitor_SMD:C_0603_1608Metric"',
                    '    (property "Reference" "C1")',
                    "  )",
                    '  (footprint "RES_100Ω"',
                    '    (property "Reference" "R3")',
                    '    (property "Value" "R0603")',
                    '    (property "MPN" "")',
                    "  )",
                    ")",
                ]
            )
        )

        pcb = read_from_file(str(board))
        assert isinstance(pcb, Pcb)

        assert pcb.footprint[0].description == "IGNORED-DESCRIPTION"
        assert manufacturer(pcb.footprint[0]) == "Yageo"
        assert manufacturer(pcb.footprint[3]) == ""
        assert manufacturer_part_number(pcb.footprint[0]) == "RES-0603-10K"
        assert footprint_reference(pcb.footprint[0]) == "R1"
        assert bom_footprint(pcb.footprint[0], "R1") == "10k"
        assert bom_footprint(pcb.footprint[3], "R3") == "R0603"
        assert manufacturer_part_number(pcb.footprint[2]) is None
        assert manufacturer_part_number(pcb.footprint[3]) == "RES_100Ω"

        assert bom_csv_rows(pcb) == [
            ["Manufacturer", "Manufacturer Part Number", "Footprint", "References", "Quantity"],
            ["Yageo", "RES-0603-10K", "10k", "R1,R2", "2"],
            ["", "RES_100Ω", "R0603", "R3", "1"],
        ]
