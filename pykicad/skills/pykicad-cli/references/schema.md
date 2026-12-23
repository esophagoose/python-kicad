# PyKiCad JSON Schema v1

Use this reference when writing `jq` expressions or code that consumes
`pykicad json` and `pykicad inspect` output. The adjacent
`pykicad-document-v1.schema.json` file is a machine-readable schema for the
stable core of full-document exports.

## Full-document envelope

```json
{
  "schema": "pykicad.document",
  "schema_version": 1,
  "document_type": "pcb | footprint | schematic | netlist | design_rules",
  "document": {}
}
```

The value of `document` depends on `document_type`. Known fields may be added
without incrementing `schema_version`; removing, renaming, or changing the
meaning of a contracted field requires a new version.

Serialization rules:

- Optional fields with no value are omitted, not emitted as `null`.
- Empty modeled collections, false values, and model defaults are retained.
- Enums are strings and tuples are arrays.
- Arrays preserve KiCad source order.
- `position` replaces the model/source field `at`; `timestamp` replaces
  `tstamp`; `library_id` replaces `lib_id`.
- Unmodeled KiCad tags appear under `extensions` on the nearest modeled object.
  Positional values in an extension use `arguments`; anonymous lists use
  `items`. Extension contents are not a stable schema contract.

## Common shapes

### Position and point

```json
{"x": 10.0, "y": 20.0, "angle": 90.0, "unlocked": false}
```

`angle` and `unlocked` are omitted for point-only fields. PCB coordinates are
millimetres and angles are degrees.

### Net reference

```json
{"code": 1, "name": "GND"}
```

Either `code` or `name` may be absent when it cannot be resolved. An object
without either field is not emitted.

### Property

```json
{
  "name": "Reference",
  "value": "U1",
  "position": {"x": 0.0, "y": 0.0, "angle": 0.0},
  "effects": {},
  "extensions": {}
}
```

Only `name` and `value` are universally required.

## PCB document

```json
{
  "version": 20260206,
  "generator": "pcbnew",
  "generator_version": "10.0",
  "general": {},
  "paper": "A4",
  "layers": [],
  "properties": [],
  "nets": [],
  "footprints": [],
  "graphics": [],
  "tracks": [],
  "embedded_fonts": false,
  "zones": [],
  "groups": [],
  "extensions": {}
}
```

Stable collection names are plural. `general`, `paper`, `generator_version`,
`embedded_fonts`, and `extensions` are optional.

Important PCB records:

```json
{
  "name": "Package_QFP:LQFP-64_10x10mm_P0.5mm",
  "reference": "U1",
  "value": "STM32F405",
  "layer": "F.Cu",
  "position": {"x": 112.5, "y": 73.25, "angle": 90.0},
  "properties": [],
  "texts": [],
  "lines": [],
  "rectangles": [],
  "arcs": [],
  "circles": [],
  "polygons": [],
  "pads": []
}
```

```json
{
  "number": "1",
  "pad_type": "smd",
  "shape": "roundrect",
  "position": {"x": -1.4, "y": 0.0, "angle": 0.0},
  "absolute_position": {"x": 111.1, "y": 73.25, "angle": 90.0},
  "size": {"width": 1.25, "height": 1.75},
  "layers": ["F.Cu", "F.Mask", "F.Paste"],
  "net": {"name": "+3V3"}
}
```

Footprint `reference` and `value` are resolved from footprint text or properties.
Pad `position` is footprint-local; `absolute_position` is in board coordinates.

Entries in `graphics` have a `graphic_type` discriminator such as `gr_text`,
`gr_line`, `gr_rect`, `gr_circle`, `gr_arc`, or `gr_poly`. Entries in `tracks`
have a `track_type` discriminator of `segment`, `via`, or `arc`. Track and zone
`net` values use the normalized net-reference shape.

## Standalone footprint document

Standalone `.kicad_mod` exports use `document_type: "footprint"` and the same
footprint object shape documented above. Because there is no board placement,
pad `position` remains footprint-local and `absolute_position` is omitted.

The inspect summary contains `name`, optional `layer`, and counts for
`properties`, `texts`, `graphics`, and `pads`.

## Schematic document

```json
{
  "version": 20250824,
  "generator": "eeschema",
  "generator_version": "8.0",
  "uuid": "...",
  "paper": "A4",
  "title_block": {},
  "library_symbols": [],
  "symbols": [],
  "wires": [],
  "junctions": [],
  "polylines": [],
  "texts": [],
  "global_labels": [],
  "hierarchical_labels": [],
  "labels": [],
  "sheet_instances": {},
  "extensions": {}
}
```

A placed symbol has this core shape:

```json
{
  "library_id": "Device:R",
  "reference": "R1",
  "value": "10k",
  "footprint": "Resistor_SMD:R_0805_2012Metric",
  "position": {"x": 100.0, "y": 90.0},
  "unit": 1,
  "uuid": "...",
  "properties": [],
  "extensions": {}
}
```

`reference`, `value`, and `footprint` are resolved from placed-symbol fields or
properties and are omitted when unavailable. The CLI does not derive schematic
electrical connectivity.

## Exported netlist document

```json
{
  "design": {},
  "components": [],
  "library_parts": [],
  "libraries": [],
  "nets": [],
  "version": "D",
  "extensions": {}
}
```

`libraries` is always normalized to an array. Component `ref` becomes
`reference`, component `property` becomes `properties`, net `class_name` becomes
`class`, and `libparts` becomes `library_parts`.

Netlist nets have the core shape:

```json
{
  "code": "1",
  "name": "Net-(R1-Pad1)",
  "class": "Default",
  "nodes": [
    {"ref": "R1", "pin": "1", "pinfunction": "A", "pintype": "passive"}
  ]
}
```

## Design rules document

Custom design rule (`.kicad_dru`) exports list rules in file order; KiCad gives
later rules precedence:

```json
{
  "version": 1,
  "rules": [
    {
      "name": "Via size",
      "layer": "outer",
      "condition": "A.Type == 'via'",
      "constraints": [
        {
          "type": "hole_size",
          "arguments": [],
          "min": "0.3mm",
          "within_diff_pairs": false
        },
        {
          "type": "disallow",
          "arguments": ["micro_via"],
          "within_diff_pairs": false
        }
      ],
      "severity": "warning"
    }
  ]
}
```

`version` is omitted when the file has no version clause. Constraint `min`,
`opt`, and `max` are KiCad expression strings exactly as written, including
units such as `mm` or `mil`; they are not converted to numbers. `arguments`
holds the values after the constraint type: disallowed item types, an
`assertion` expression, or a `zone_connection` style. Comments are not
exported. An unmodeled clause appears under `extensions` as one argument array
per occurrence.

## Inspect envelope

```json
{
  "schema": "pykicad.inspect",
  "schema_version": 1,
  "document_type": "pcb",
  "summary": {
    "version": 20260206,
    "generator": "pcbnew",
    "generator_version": "10.0",
    "counts": {}
  }
}
```

Count keys by document type:

- PCB: `layers`, `nets`, `footprints`, `pads`, `graphics`, `tracks`,
  `segments`, `vias`, `arcs`, `zones`, `groups`.
- Footprint: `properties`, `texts`, `graphics`, `pads`.
- Schematic: `library_symbols`, `symbols`, `wires`, `junctions`, `polylines`,
  `texts`, `labels`, `global_labels`, `hierarchical_labels`.
- Netlist: `components`, `library_parts`, `libraries`, `nets`, `nodes`.
- Design rules: `rules`, `constraints`. The summary also has `version` when the
  file declares one.

Netlists omit generator metadata because exported netlist models do not provide
it at the document root.
