# Changelog

All notable changes to `python-kicad` are documented here.

## 0.5.0

- Establish `python-kicad` as the distribution name and `pykicad` as the
  import package.
- Support released KiCad 6 and newer schematic and PCB format variants through
  a unified Pydantic model family.
- Add strict, lossless S-expression parsing and validation.
- Add exact round-tripping for unchanged PCB documents.
- Add BOM helpers and retain repository utilities for KiCad project workflows.
- Remove the incomplete SVG export API.
