import pytest
from pathlib import Path

from pykicad.models.pcb import Pcb
from pykicad.models.schematic import Schematic
from pykicad.parser.kicad_sexp import (read_in_schematic_from_kicad_sch,
                                       read_in_schematic_from_string,
                                       read_in_pcb_from_kicad_pcb)
from tests._pcb_examples import STM32F4_REV2_PCB_PATH


class TestIntegration:
    """Integration tests for the full parsing pipeline"""

    @staticmethod
    def _accepted_example_boards():
        threshold = 20211226
        accepted = []
        for path in sorted(Path("examples").glob("*.kicad_pcb")):
            version = None
            for line in path.read_text(errors="replace").splitlines()[:12]:
                line = line.strip()
                if line.startswith("(version "):
                    version = int(line.split()[1].rstrip(")"))
                    break
            if version is not None and version >= threshold:
                accepted.append((path, version))
        return accepted

    def test_parse_sample_schematic_integration(self):
        """Test parsing the complete sample schematic file"""
        schematic = read_in_schematic_from_kicad_sch("testdata/sample.kicad_sch")

        # Verify it's a valid Schematic object
        assert isinstance(schematic, Schematic)

        # Test all required fields are present and have correct types
        assert isinstance(schematic.version, int)
        assert isinstance(schematic.generator, str)
        assert isinstance(schematic.generator_version, str)
        assert isinstance(schematic.uuid, str)
        assert isinstance(schematic.paper, str)

        # Test specific values from the sample file
        assert schematic.version == 20250824, "Wrong version"
        assert schematic.generator == "eeschema", "Wrong generator"
        assert schematic.generator_version == "8.0", "Wrong generator version"
        assert schematic.uuid == "11111111-1111-1111-1111-111111111111", "Wrong UUID"
        assert schematic.paper == "A4", "Wrong paper"

    def test_error_handling_invalid_content(self):
        """Test error handling with invalid content"""
        with pytest.raises(Exception):
            read_in_schematic_from_string("invalid content")

    def test_error_handling_empty_content(self):
        """Test error handling with empty content"""
        with pytest.raises(Exception):
            read_in_schematic_from_string("")

    def test_error_handling_missing_required_fields(self):
        """Test error handling with missing required fields"""
        invalid_content = """
        (kicad_sch
          (version 20231120)
          (generator "eeschema")
          (generator_version "8.0")
          (uuid "test-uuid")
          # Missing paper field
        )
        """
        with pytest.raises(Exception):
            read_in_schematic_from_string(invalid_content)

    @staticmethod
    def _footprint_by_reference(pcb: Pcb, reference: str):
        for footprint in pcb.footprints:
            for prop in footprint.properties:
                if prop.name == "Reference" and prop.value == reference:
                    return footprint
        raise AssertionError(f"Footprint {reference!r} not found")

    def test_parse_stm32f4_board_integration(self):
        """Test parsing the shared STM32F4 KiCad board end-to-end"""
        pcb = read_in_pcb_from_kicad_pcb(str(STM32F4_REV2_PCB_PATH))

        assert isinstance(pcb, Pcb)
        assert pcb.version == 20260206
        assert pcb.general is not None
        assert pcb.general.thickness == 1.6
        assert pcb.setup is not None
        assert len(pcb.layers) == 22
        assert len(pcb.footprints) == 54
        assert len(pcb.graphic_items) == 35
        assert len(pcb.tracks) == 312
        assert len(pcb.zones) == 2
        assert len(pcb.groups) == 0

        footprint = self._footprint_by_reference(pcb, "U2")
        assert footprint.name == "Package_QFP:LQFP-64_10x10mm_P0.5mm"
        assert len(footprint.pads) == 64

        pad = footprint.pads[0]
        assert pad.number == "1"
        assert pad.net is not None
        assert pad.net.name == "+3V3"

    def test_parse_stm32f4_power_plane_zones(self):
        """The STM32F4 example keeps named power plane layers on its zones"""
        pcb = read_in_pcb_from_kicad_pcb(str(STM32F4_REV2_PCB_PATH))

        assert [zone.layers for zone in pcb.zones] == [["In1.Cu"], ["In2.Cu"]]
        assert [zone.net_name for zone in pcb.zones] == ["GND", "+3V3"]

    def test_parse_supported_example_boards(self):
        """All example boards at or above the supported version threshold should parse"""
        failures = []

        for path, version in self._accepted_example_boards():
            try:
                pcb = read_in_pcb_from_kicad_pcb(str(path))
                assert isinstance(pcb, Pcb)
            except Exception as exc:
                failures.append(f"{path} ({version}): {type(exc).__name__}: {exc}")

        assert not failures, "\n".join(failures)
