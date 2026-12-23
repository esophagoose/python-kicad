---
name: pykicad-cli
description: Inspect and analyze KiCad PCB, standalone footprint, schematic, exported netlist, and custom design rule files through the python-kicad semantic JSON CLI. Use when working with .kicad_pcb, .kicad_mod, .kicad_sch, or .kicad_dru files, KiCad S-expression netlists, footprints, pads, nets, tracks, zones, symbols, labels, DRC rules, connectivity-related questions, or when direct S-expression parsing would be cumbersome.
---

# PyKiCad CLI

Use `pykicad` as the first inspection layer for KiCad design files. Prefer its
semantic JSON over reading large S-expressions directly.

## Inspect a design

1. Locate candidate files with
   `rg --files -g '*.kicad_pcb' -g '*.kicad_mod' -g '*.kicad_sch' -g '*.kicad_dru'`.
2. Run a cheap inventory before requesting the full document:

   ```bash
   pykicad inspect path/to/design.kicad_pcb --compact
   ```

3. Export the full document and select only relevant data with `jq`:

   ```bash
   pykicad json path/to/design.kicad_pcb |
     jq '.document.footprints[] | select(.reference == "U1")'
   ```

4. Read [references/schema.md](references/schema.md) before writing a nontrivial
   query or consuming the JSON programmatically. Use
   [references/pykicad-document-v1.schema.json](references/pykicad-document-v1.schema.json)
   when a machine-readable core schema is needed.

If `pykicad` is unavailable, check `python -m pykicad --version`. Recommend
installing the `python-kicad` distribution when neither entry point exists; do
not recommend the unrelated `pykicad` distribution.

## Query patterns

```bash
# Footprint identity and placement
pykicad json board.kicad_pcb |
  jq '.document.footprints[] | {reference, value, name, layer, position}'

# Pads and board-level coordinates for one component
pykicad json board.kicad_pcb |
  jq '.document.footprints[] | select(.reference == "U1") | .pads[] |
      {number, net, layers, position, absolute_position}'

# Unique pad net names
pykicad json board.kicad_pcb |
  jq '[.document.footprints[].pads[].net.name] | map(select(. != null)) | unique'

# Tracks or zones on a named net
pykicad json board.kicad_pcb |
  jq '.document.tracks[] | select(.net.name == "GND")'
pykicad json board.kicad_pcb |
  jq '.document.zones[] | select(.net.name == "GND")'

# Placed schematic symbols
pykicad json design.kicad_sch |
  jq '.document.symbols[] | {reference, value, footprint, library_id, position}'

# Standalone footprint pads (coordinates remain footprint-local)
pykicad json reusable.kicad_mod |
  jq '.document | {name, reference, value, pads}'

# Netlist nodes
pykicad json exported.net |
  jq '.document.nets[] | {name, nodes}'

# Custom design rules and their constraints
pykicad json project.kicad_dru |
  jq '.document.rules[] | {name, layer, condition, constraints}'
```

Use `-` for UTF-8 stdin and `--compact` when retaining the entire export:

```bash
some-command | pykicad json - --compact
```

## Interpret output correctly

- Treat `position` on a footprint as board coordinates.
- Treat a pad's `position` as footprint-local and `absolute_position` as board
  coordinates. Coordinates are millimetres; angles are degrees.
- Treat normalized PCB `net` values as objects containing available `code`
  and/or `name` fields.
- Treat fields under `extensions` as best-effort preservation of unmodeled KiCad
  tags. Do not assume their internal shape is a stable API.
- Expect absent optional fields to be omitted. Empty modeled collections and
  false/default values remain present.
- Preserve source order when reporting or correlating array entries unless the
  task explicitly calls for sorting.

## Respect the read-only boundary

The JSON CLI is an inspection interface, not a round-trip editing format. Do not
edit exported JSON expecting it to update the KiCad source. Use the repository's
supported model or source-editing workflow for requested changes, then re-run
`pykicad inspect` or a targeted JSON query to verify them.

Read the KiCad S-expression directly only when exact quoting, numeric spelling,
comments, whitespace, or an unmodeled extension is essential to the task.
