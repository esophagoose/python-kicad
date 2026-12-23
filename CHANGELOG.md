# Changelog

All notable changes to `python-kicad` are documented here.

## Unreleased

## 0.8.0

- Read and write `.kicad_dru` custom design rule files as `DesignRules`, with
  byte-exact output for unchanged files and comment-preserving edits.
- Export design rules through `pykicad json` and `pykicad inspect` as the
  `design_rules` document type.
- Fix source-preserving writes that replace one node with several, which failed
  with overlapping patches, and keep the source text of moved nodes.

## 0.7.0

- Preserve bare symbols and quoted strings separately through parsing and PCB
  serialization, fixing unloadable custom-pad footprints and zone smoothing.
- Use model-specific keyword rules instead of guessing keywords in unmodeled
  fields, and detect and validate edits that change only an atom's quoting.

## 0.6.1

- Preserve untouched PCB source when writing modified parsed documents instead
  of regenerating the entire file with canonical formatting.
- Validate source-preserving writes against the modified model and fail safely
  when a change cannot be represented surgically.
- Format inserted, changed, and constructed PCB content like KiCad 10, including
  tab-aware indentation, aligned multiline closings, point-list packing, and
  KiCad-compatible floating-point spelling.
- Add `PcbBuilder.add_graphic_arc()` for authored three-point board graphics.

## 0.6.0

- Add canonical structured serialization for new and modified PCB models while
  retaining byte-exact output for unchanged parsed boards.
- Add `PcbBuilder.create()` with a modern KiCad 10 layer stack.
- Read and write standalone footprint documents through the public API.
- Add typed PCB stroke, justification, setup, and modern zone/via support.
- Add `PcbBuilder` and `FootprintBuilder` authoring helpers for nets, copper
  layers, graphics, vias, zones, footprints, properties, placement, and side
  mirroring while keeping `models` limited to data models and validation.
- Keep source provenance and exact unchanged-file output in `KicadDocument`,
  with loading in `pykicad.io` and structured serialization in
  `pykicad.writer`.
- Share model tags and positional symbol rules between PCB parsing and writing.
- Add reusable footprint instantiation and direct `.kicad_mod` placement with
  fresh identifiers, reference customization, side transforms, and pad-net
  mapping.
- Add the `pykicad json` and `pykicad inspect` commands for versioned,
  agent-friendly JSON export of PCB, footprint, schematic, and netlist
  documents.
- Add public `export_json_data()` and `inspect_document()` helpers.
- Bundle a reusable `pykicad-cli` agent skill and add `pykicad skill copy` for
  installing it into a project's skill directory.

## 0.5.0

- Establish `python-kicad` as the distribution name and `pykicad` as the
  import package.
- Support released KiCad 6 and newer schematic and PCB format variants through
  a unified Pydantic model family.
- Add strict, lossless S-expression parsing and validation.
- Add exact round-tripping for unchanged PCB documents.
- Add BOM helpers and retain repository utilities for KiCad project workflows.
- Remove the incomplete SVG export API.
