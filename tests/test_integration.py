import pytest
from pathlib import Path

from pykicad.models.pcb import Pcb
from pykicad.models.schematic import Schematic
from pykicad.parser.kicad_sexp import (read_in_schematic_from_kicad_sch,
                                       read_in_schematic_from_string,
                                       read_in_pcb_from_kicad_pcb)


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

    def test_parse_board_with_all_primitives_integration(self):
        """Test parsing a modern KiCad board fixture end-to-end"""
        pcb = read_in_pcb_from_kicad_pcb(
            "kiutils/tests/testdata/board/test_boardWithAllPrimitives"
        )

        assert isinstance(pcb, Pcb)
        assert pcb.version == 20211014
        assert pcb.general is not None
        assert pcb.general.thickness == 19.11
        assert pcb.setup is not None
        assert pcb.setup.stackup is not None
        assert len(pcb.layers) == 59
        assert len(pcb.footprints) == 3
        assert len(pcb.graphic_items) >= 5
        assert len(pcb.tracks) >= 20
        assert len(pcb.zones) == 2
        assert len(pcb.groups) == 1

        footprint = pcb.footprints[0]
        assert footprint.name == "test"
        assert len(footprint.pads) >= 10

        castellated_pad = next(
            pad for pad in footprint.pads if pad.number == "2" and pad.drill is not None
        )
        assert castellated_pad.drill.shape == "oval"
        assert castellated_pad.remove_unused_layers is True
        assert castellated_pad.keep_end_layers is True

    def test_parse_zone_layer_shorthand_variants(self):
        """Zone layer shorthands should be retained as explicit layer lists"""
        outer_layers_zone_board = read_in_pcb_from_kicad_pcb(
            "kiutils/tests/testdata/board/test_zoneOnOuterLayersOnly"
        )
        wildcard_zone_board = read_in_pcb_from_kicad_pcb(
            "kiutils/tests/testdata/board/test_zoneOnAllLayersWildcard"
        )

        assert outer_layers_zone_board.zones[0].layers == ["F&B.Cu"]
        assert wildcard_zone_board.zones[0].layers == ["*.Cu"]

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
