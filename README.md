# Python KiCad

A Python library for parsing and interacting with KiCad files, including schematics and PCBs.

## SVG Export

`Pcb` objects can be exported directly to SVG:

```python
from pykicad.parser.kicad_sexp import read_in_pcb_from_kicad_pcb

pcb = read_in_pcb_from_kicad_pcb("board.kicad_pcb")
svg = pcb.to_svg()
pcb.write_svg("board.svg")
```

The renderer covers board graphics, tracks, vias, zones, footprint primitives, pads, and text.

## BOM Export

The `pykicad.bom` helpers can export a BOM CSV grouped by manufacturer part number:

```python
from pykicad.bom import bom_rows, to_bom_csv, write_bom_csv
from pykicad.parser.kicad_sexp import read_in_pcb_from_kicad_pcb

pcb = read_in_pcb_from_kicad_pcb("board.kicad_pcb")
rows = bom_rows(pcb)
csv_text = to_bom_csv(pcb)
write_bom_csv(pcb, "board-bom.csv")
```

Each BOM line is grouped by manufacturer part number, using the footprint description first and falling back to the footprint name when no description is present.

## PCB Scripts

The `scripts/` folder also includes small command-line utilities for `.kicad_pcb` files:

```bash
uv run python scripts/add_silkscreen.py board.kicad_pcb "HELLO" 10 20 --layer top
uv run python scripts/filter.py board.kicad_pcb footprints --reference 'R*' --layer F.Cu
uv run python scripts/filter.py board.kicad_pcb pads --net GND --pad-type smd
```

## Running Tests

```bash
uv run pytest
```

Run a subset (examples):

```bash
uv run pytest tests/test_parser.py
uv run pytest -k pcb
```
