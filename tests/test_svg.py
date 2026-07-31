from pathlib import Path

from pykicad.models.pcb import Pcb


class TestPcbSvgExport:
    def test_to_svg_renders_core_primitives(self):
        pcb = Pcb.model_validate(
            {
                "version": 20240101,
                "generator": "pcbnew",
                "graphic_item": [
                    {
                        "graphic_type": "gr_line",
                        "start": [0, 0],
                        "end": [20, 0],
                        "width": 0.3,
                    },
                    {
                        "graphic_type": "gr_circle",
                        "center": [10, 10],
                        "end": [13, 10],
                        "width": 0.2,
                    },
                    {
                        "graphic_type": "gr_text",
                        "text": "U1",
                        "at": [5, 5, 45],
                    },
                ],
                "track": [
                    {
                        "track_type": "segment",
                        "start": [0, 0],
                        "end": [0, 15],
                        "width": 0.5,
                        "layer": "F.Cu",
                        "net": 1,
                    },
                    {
                        "track_type": "via",
                        "at": [10, 5],
                        "size": 1.2,
                        "drill": 0.6,
                        "layers": ["F.Cu", "B.Cu"],
                    },
                    {
                        "track_type": "arc",
                        "start": [20, 0],
                        "mid": [25, 5],
                        "end": [20, 10],
                        "width": 0.25,
                        "layer": "B.Cu",
                        "net": 1,
                    },
                ],
                "zone": [
                    {
                        "net": 1,
                        "net_name": "GND",
                        "layer": "F.Cu",
                        "layers": ["F.Cu"],
                        "hatch": ["edge", 0.5],
                        "polygon": {"pts": {"xy": [[0, 0], [20, 0], [20, 10], [0, 10]]}},
                        "min_thickness": 0.15,
                    }
                ],
            }
        )

        svg = pcb.to_svg()

        assert svg.startswith('<?xml version="1.0" encoding="UTF-8"?>')
        assert '<svg xmlns="http://www.w3.org/2000/svg"' in svg
        assert "<polygon" in svg
        assert "<line" in svg
        assert "<circle" in svg
        assert "<path" in svg
        assert ">U1</text>" in svg

    def test_to_svg_renders_footprint_pads_and_rotation(self):
        pcb = Pcb.model_validate(
            {
                "version": 20240101,
                "generator": "pcbnew",
                "footprint": [
                    {
                        "name": "Test:Part",
                        "layer": "F.Cu",
                        "at": [50, 25, 90],
                        "pads": [
                            {
                                "number": "1",
                                "pad_type": "smd",
                                "shape": "rect",
                                "at": [2, 0, 0],
                                "size": [1.6, 0.8],
                                "layers": ["F.Cu"],
                            }
                        ],
                        "fp_text": [
                            {
                                "name": "reference",
                                "value": "REF**",
                                "at": [0, -2, 0],
                            }
                        ],
                    }
                ],
            }
        )

        svg = pcb.to_svg()

        assert 'transform="rotate(-90' in svg
        assert "REF**</text>" in svg
        assert 'fill-opacity="0.45"' in svg

    def test_write_svg_persists_output(self, tmp_path: Path):
        pcb = Pcb.model_validate(
            {
                "version": 20240101,
                "generator": "pcbnew",
                "graphic_item": [
                    {
                        "graphic_type": "gr_line",
                        "start": [0, 0],
                        "end": [10, 0],
                        "width": 0.2,
                    }
                ],
            }
        )

        output = tmp_path / "board.svg"
        returned = pcb.write_svg(output)

        assert returned == output
        assert output.exists()
        assert "<svg" in output.read_text()
