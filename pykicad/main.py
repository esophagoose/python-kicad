import argparse

import pykicad.models.pcb as pcb_types
import pykicad.models.schematic as sch_types
from pykicad.parser.declarative import read_from_file


def read_kicad_sch(filename: str):
    schematic = read_from_file(filename)
    if not isinstance(schematic, sch_types.Schematic):
        raise ValueError("Expected a KiCad schematic document.")

    print("\nKiCad Schematic Analysis:")
    print(f"Version: {schematic.version}")
    print(f"Generator: {schematic.generator}")
    print(f"Generator Version: {schematic.generator_version}")
    print(f"UUID: {schematic.uuid}")
    print(f"Paper Size: {schematic.paper}")

    assert schematic.version == 20250824
    assert schematic.generator == "eeschema"
    assert schematic.generator_version == "8.0"
    assert schematic.uuid == "11111111-1111-1111-1111-111111111111"
    assert schematic.paper == "A4"

    if schematic.title_block:
        print(f"Title: {schematic.title_block.title}")
        print(f"Date: {schematic.title_block.date}")
        print(f"Revision: {schematic.title_block.rev}")
        print(f"Company: {schematic.title_block.company}")

    # Count elements
    wire_count = len(schematic.wires) if schematic.wires else 0
    junction_count = len(schematic.junctions) if schematic.junctions else 0
    polyline_count = len(schematic.polyline) if schematic.polyline else 0
    lib_symbol_count = len(schematic.lib_symbols) if schematic.lib_symbols else 0
    label_count = len(schematic.labels) if schematic.labels else 0
    hierarchical_label_count = (
        len(schematic.hierarchical_labels) if schematic.hierarchical_labels else 0
    )
    global_label_count = len(schematic.global_labels) if schematic.global_labels else 0

    print(f"\nSchematic Elements:")
    print(f"Wires: {wire_count}")
    print(f"Junctions: {junction_count}")
    print(f"Polylines: {polyline_count}")
    print(f"Global Labels: {global_label_count}")
    print(f"Labels: {label_count}")
    print(f"Hierarchical Labels: {hierarchical_label_count}")
    print(f"Library Symbols: {lib_symbol_count}")

    # Show some library symbol details
    if schematic.lib_symbols and len(schematic.lib_symbols) > 0:
        print(f"\nLibrary Symbol Examples:")
        for i, lib_symbol in enumerate(schematic.lib_symbols[:3]):  # Show first 3
            print(f"  {i+1}. {lib_symbol.library}")
            print(f"     pin_numbers: {lib_symbol.pin_numbers}")
            print(f"     exclude_from_sim: {lib_symbol.exclude_from_sim}")
            print(f"     in_bom: {lib_symbol.in_bom}")
            print(f"     on_board: {lib_symbol.on_board}")
            if lib_symbol.properties:
                print(f"     properties: {len(lib_symbol.properties)}")
            print()

    # Show some wire details
    if schematic.wires and len(schematic.wires) > 0:
        print(f"Wire Examples:")
        for i, wire in enumerate(schematic.wires[:3]):  # Show first 3
            print(f"  {i+1}. UUID: {wire.uuid}")
            print(f"     Points: {len(wire.points)}")
            print(f"     Stroke width: {wire.stroke.width}")
            print(f"     Stroke type: {wire.stroke.type}")
            print()

    # Show some junction details
    if schematic.junctions and len(schematic.junctions) > 0:
        print(f"Junction Examples:")
        for i, junction in enumerate(schematic.junctions[:3]):  # Show first 3
            print(f"  {i+1}. At: {junction.at}")
            print(f"     Diameter: {junction.diameter}")
            print(f"     Color: {junction.color}")
            print(f"     UUID: {junction.uuid}")
            print()

    # Show some label details
    if schematic.labels:
        print(f"\nLabel Examples:")
        for i, label in enumerate(schematic.labels):
            print(f"  {i+1}. Name: {label.name}")
            print(f"     Position: {label.at}")
            print(f"     Fields Autoplaced: {label.fields_autoplaced}")
            print(f"     Effects: {label.effects}")
            print(f"     UUID: {label.uuid}")
            print()
    return schematic


def read_kicad_pcb(filename: str):
    pcb = read_from_file(filename)
    if not isinstance(pcb, pcb_types.Pcb):
        raise ValueError("Expected a KiCad PCB document.")
    print(f"PCB Version: {pcb.version}")
    print(f"PCB Generator: {pcb.generator}")
    if pcb.generator_version:
        print(f"PCB Generator Version: {pcb.generator_version}")
    if pcb.paper:
        print(f"Paper: {pcb.paper}")
    if pcb.general:
        print("General:")
        general = pcb.general
        if hasattr(general, "thickness") and general.thickness is not None:
            print(f"  Thickness: {general.thickness}")
        if (
            hasattr(general, "legacy_teardrops")
            and general.legacy_teardrops is not None
        ):
            print(f"  Legacy Teardrops: {general.legacy_teardrops}")

    # Layers info
    if pcb.layers:
        print(f"\nLayers ({len(pcb.layers)}):")
        for i, layer in enumerate(pcb.layers):
            print(
                f"  {i+1}. Number: {layer.number}, Name: {layer.name}, Type: {layer.layer_type}, User Name: {getattr(layer, 'user_name', None)}"
            )
    else:
        print("No layers found.")

    # Nets info
    if pcb.nets:
        print(f"\nNets ({len(pcb.nets)}):")
        for i, net in enumerate(pcb.nets[:5]):  # Show first 5 nets
            print(f"  {i+1}. Code: {net.code}, Name: {net.name}")
        if len(pcb.nets) > 5:
            print(f"  ... ({len(pcb.nets) - 5} more nets)")

    # Footprints info
    if pcb.footprint:
        print(f"\nFootprints ({len(pcb.footprint)}):")
        for i, fp in enumerate(pcb.footprint[:3]):  # Show first 3 footprints
            print(f"  {i+1}. Name: {fp.name}")
            print(f"     Layer: {fp.layer}")
            print(f"     UUID: {fp.uuid}")
            if fp.at:
                print(f"     At: {fp.at}")
            print(f"     Pads: {len(fp.pads)}")
            print(f"     Properties: {len(fp.property)}")
            print(f"     FP Texts: {len(fp.fp_text)}")
            print(f"     Embedded Fonts: {fp.embedded_fonts}")
            print()
        if len(pcb.footprint) > 3:
            print(f"  ... ({len(pcb.footprint) - 3} more footprints)")

    # Properties info
    if pcb.property:
        print(f"\nProperties ({len(pcb.property)}):")
        for i, prop in enumerate(pcb.property[:3]):
            print(
                f"  {i+1}. Key: {getattr(prop, 'key', None)}, Value: {getattr(prop, 'value', None)}"
            )
        if len(pcb.property) > 3:
            print(f"  ... ({len(pcb.property) - 3} more properties)")

    # Setup info
    if pcb.setup:
        print("\nSetup:")
        setup = pcb.setup
        if (
            hasattr(setup, "pad_to_mask_clearance")
            and setup.pad_to_mask_clearance is not None
        ):
            print(f"  Pad to Mask Clearance: {setup.pad_to_mask_clearance}")
        if (
            hasattr(setup, "allow_soldermask_bridges_in_footprints")
            and setup.allow_soldermask_bridges_in_footprints is not None
        ):
            print(
                f"  Allow Soldermask Bridges: {setup.allow_soldermask_bridges_in_footprints}"
            )
        if hasattr(setup, "tenting") and setup.tenting is not None:
            print(f"  Tenting: {setup.tenting}")
        if hasattr(setup, "pcbplotparams") and setup.pcbplotparams is not None:
            params = setup.pcbplotparams
            print("  PCB Plot Params:")
            for key, value in params.__dict__.items():
                print(f"    {key}: {value}")

    if pcb.embedded_fonts is not None:
        print(f"\nEmbedded Fonts: {pcb.embedded_fonts}")

    return pcb


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Parse and display schematic information."
    )
    parser.add_argument("filename", type=str, help="Path to the Kicad file.")
    args = parser.parse_args()

    if args.filename.strip().endswith(".kicad_sch"):
        sch = read_kicad_sch(args.filename)
    elif args.filename.strip().endswith(".kicad_pcb"):
        pcb = read_kicad_pcb(args.filename)
    else:
        raise ValueError(f"Unsupported file extension: {args.filename}")
