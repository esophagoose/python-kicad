from __future__ import annotations

import difflib
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from pykicad import (
    DesignRules,
    export_json_data,
    inspect_document,
    read_from_file,
    read_from_string,
    write_to_file,
    write_to_string,
)
from pykicad.cli import main
from pykicad.models.design_rules import Constraint, Rule
from pykicad.parser.design_rules import parse_design_rules
from pykicad.parser.sexp import SexpSymbol


SAMPLE = """(version 1)
# Rules for a 2-layer board. Don't let (parentheses) or 'quotes' confuse this.

(rule "Track width, outer"
\t(layer outer)
\t(condition "A.Type == 'track'")
\t(constraint track_width (min 0.127mm) (opt 0.20mm)))

(rule HV
\t#(severity ignore)
\t(constraint clearance (min 1.5mm))
\t(condition "A.hasNetclass('HV')")
)

(rule "Keep out"
\t(layer "?.Silkscreen")
\t(constraint disallow track via zone)
\t(constraint assertion "A.Size_X >= 0.25mm")
\t(constraint zone_connection solid)
\t(constraint skew (max 0.5mm) (within_diff_pairs))
\t(severity warning))
"""


def _read(text: str):
    document = read_from_string(text)
    assert isinstance(document.model, DesignRules)
    return document


def _changed_lines(before: str, after: str) -> list[str]:
    return [
        line
        for line in difflib.unified_diff(
            before.splitlines(), after.splitlines(), lineterm="", n=0
        )
        if line[:1] in "+-" and not line.startswith(("+++", "---"))
    ]


def test_parses_rules_constraints_and_comments() -> None:
    rules = _read(SAMPLE).model

    assert rules.version == 1
    assert [rule.name for rule in rules.rules] == [
        "Track width, outer",
        "HV",
        "Keep out",
    ]
    track, high_voltage, keep_out = rules.rules
    assert track.layer == "outer"
    assert track.condition == "A.Type == 'track'"
    assert track.constraints == [
        Constraint(type="track_width", min="0.127mm", opt="0.20mm")
    ]
    assert high_voltage.severity is None
    assert high_voltage.constraints[0].min == "1.5mm"
    assert keep_out.layer == "?.Silkscreen"
    assert keep_out.severity == "warning"
    assert [(c.type, c.arguments) for c in keep_out.constraints[:3]] == [
        ("disallow", ["track", "via", "zone"]),
        ("assertion", ["A.Size_X >= 0.25mm"]),
        ("zone_connection", ["solid"]),
    ]
    assert keep_out.constraints[3].max == "0.5mm"
    assert keep_out.constraints[3].within_diff_pairs is True


@pytest.mark.parametrize(
    "text",
    [
        SAMPLE,
        SAMPLE.replace("\n", "\r\n"),
        SAMPLE.rstrip("\n"),
        SAMPLE.replace("\t", "    "),
        "(version 1.1)\n(rule x (constraint hole_size (max 5.6mm))"
        " (condition \"A.Pad_Type == 'NPTH'\"))",
        '(version 1)\n(rule "Pads" (constraint clearance (min "0.1mm"))'
        " (constraint hole_to_hole (min 0)))\n",
    ],
)
def test_unchanged_document_writes_byte_for_byte(text: str) -> None:
    document = _read(text)

    assert not document.is_modified
    assert write_to_string(document) == text


@pytest.mark.parametrize("text", ["", "\n", "# Only a comment\n", "  # indented\n#x"])
def test_empty_and_comment_only_files_need_the_file_extension(
    tmp_path: Path, text: str
) -> None:
    path = tmp_path / "board.kicad_dru"
    path.write_text(text, encoding="utf-8", newline="")

    document = read_from_file(path)

    assert document.model == DesignRules(version=None)
    assert write_to_string(document) == text
    with pytest.raises(ValueError):
        read_from_string(text)


def test_hash_starts_a_comment_only_at_the_start_of_a_line() -> None:
    rules = parse_design_rules(
        '(version 1)\n   # comment (\n(rule "#1" (condition "A.Ref == \'#x\'"))'
    )
    assert rules.rules[0].name == "#1"
    assert rules.rules[0].condition == "A.Ref == '#x'"

    with pytest.raises(ValueError, match="Line 2"):
        parse_design_rules('(version 1)\n(rule "a") # KiCad reads this as tokens\n')


def test_strings_decode_kicad_escape_sequences() -> None:
    rules = parse_design_rules(r'(version 1) (rule "a\"b\\c\x41\101\q\n")')

    assert rules.rules[0].name == 'a"b\\cAA\\q\n'


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("(version 1)\n(rule x", "Unclosed '\\(' opened at line 2"),
        ("(version 1))", "Unexpected '\\)' at line 1"),
        ('(version 1)\n(rule "x)', "Unterminated quoted string at line 2"),
        ('(version 1)\n(rule "x\ny")', "Unterminated quoted string at line 2"),
        ("(version 1)\n; Not a KiCad comment\n", "Line 2: Expected '\\(' before ';'"),
        ("(version 1)\n(rule)", "rule is missing its name"),
        ("(version 1)\n(rule x (constraint))", "constraint is missing its type"),
        (
            "(version 1)\n(rule x (condition a) (condition b))",
            "more than one 'condition'",
        ),
        ("(version 1)\n(rule x (layer))", "'layer' expects exactly one value"),
        (
            "(version 1)\n(rule x (constraint skew (within_diff_pairs yes)))",
            "no arguments",
        ),
        ("(version 1)\n(rule x (name y))", "Unexpected 'name' clause"),
        ('(version "1")', "'version' expects a number"),
        ("(version 1)\n(version 1)", "more than one 'version'"),
        ('(version 1)\n("rule" x)', "Expected a keyword"),
    ],
)
def test_invalid_rule_files_are_rejected(text: str, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        parse_design_rules(text)


def test_documents_without_version_or_rule_first_are_not_design_rules() -> None:
    with pytest.raises(ValueError, match="Unsupported KiCad document root 'rules'"):
        read_from_string("(rules (rule x (constraint clearance (min 1mm))))")


def test_editing_a_limit_changes_only_that_token() -> None:
    document = _read(SAMPLE)
    document.model.rules[1].constraints[0].min = "2mm"

    output = write_to_string(document)

    assert document.is_modified
    assert _changed_lines(SAMPLE, output) == [
        "-\t(constraint clearance (min 1.5mm))",
        "+\t(constraint clearance (min 2mm))",
    ]


def test_appended_rule_follows_the_last_rule_with_a_blank_line() -> None:
    document = _read(SAMPLE)
    document.model.rules.append(
        Rule(
            name="Via size",
            condition="A.Type == 'via'",
            constraints=[Constraint(type="via_diameter", min="0.5mm")],
        )
    )

    assert write_to_string(document) == SAMPLE + (
        '\n(rule "Via size"\n'
        "\t(condition \"A.Type == 'via'\")\n"
        "\t(constraint via_diameter (min 0.5mm)))\n"
    )


def test_deleted_rule_takes_its_lines_and_one_blank_line() -> None:
    document = _read(SAMPLE)
    del document.model.rules[1]

    output = write_to_string(document)

    assert "(rule HV" not in output
    assert "\n\n\n" not in output
    assert "# Rules for a 2-layer board." in output
    assert output.replace('(rule "Keep out"', "") == SAMPLE[
        : SAMPLE.index("(rule HV")
    ] + SAMPLE[SAMPLE.index('(rule "Keep out"') :].replace('(rule "Keep out"', "")


def test_removing_a_last_constraint_keeps_the_rule_closed_on_its_line() -> None:
    document = _read(SAMPLE)
    document.model.rules[2].constraints.pop()
    document.model.rules[2].severity = None

    output = write_to_string(document)

    assert output.endswith("\t(constraint zone_connection solid))\n")


def test_new_constraint_follows_existing_ones_in_any_clause_order() -> None:
    text = """(version 1)
(rule "Courtyard"
    (severity exclusion)
    (constraint courtyard_clearance (min 0mm))
    (condition "A.Reference == 'TP*'")
)
"""
    document = _read(text)
    document.model.rules[0].constraints.append(
        Constraint(type="silk_clearance", min="0.1mm")
    )

    output = write_to_string(document)

    assert _changed_lines(text, output) == [
        "+    (constraint silk_clearance (min 0.1mm))"
    ]
    assert read_from_string(output).model == document.model


def test_replacing_constraints_with_more_constraints_is_surgical() -> None:
    document = _read(SAMPLE)
    document.model.rules[1].constraints[:] = [
        Constraint(type="clearance", min="1.5mm"),
        Constraint(type="hole_clearance", min="0.5mm"),
    ]

    output = write_to_string(document)

    assert _changed_lines(SAMPLE, output) == [
        "+\t(constraint hole_clearance (min 0.5mm))"
    ]


def test_reordered_rules_move_verbatim_with_their_comments() -> None:
    document = _read(SAMPLE)
    document.model.rules.reverse()

    output = write_to_string(document)

    assert read_from_string(output).model == document.model
    assert "\t#(severity ignore)\n\t(constraint clearance (min 1.5mm))" in output
    assert output.index('(rule "Keep out"') < output.index("(rule HV")


def test_editing_one_rule_and_deleting_its_neighbour_keeps_comments() -> None:
    document = _read(SAMPLE)
    document.model.rules[1].name = "High voltage"
    document.model.rules[1].constraints[0].min = "2mm"
    del document.model.rules[0]

    output = write_to_string(document)

    assert '(rule "High voltage"\n\t#(severity ignore)\n' in output
    assert "Track width" not in output
    assert read_from_string(output).model == document.model


def test_rules_can_be_added_to_an_empty_or_comment_only_file(tmp_path: Path) -> None:
    path = tmp_path / "board.kicad_dru"
    path.write_text("# Fab house limits\n", encoding="utf-8")
    document = read_from_file(path)
    document.model.version = 1
    document.model.rules.append(
        Rule(name="Width", constraints=[Constraint(type="track_width", min="5mil")])
    )

    write_to_file(document, path)

    assert path.read_text(encoding="utf-8") == (
        "# Fab house limits\n\n"
        "(version 1)\n\n"
        '(rule "Width"\n'
        "\t(constraint track_width (min 5mil)))\n"
    )


def test_new_model_serializes_like_kicad_documentation() -> None:
    rules = DesignRules(
        rules=[
            Rule(
                name="HV",
                layer="outer",
                condition="A.hasNetclass('HV')",
                constraints=[Constraint(type="clearance", min="1.5mm")],
            ),
            Rule(
                name="Keep out",
                layer="F.Cu",
                constraints=[
                    Constraint(type="disallow", arguments=["track", "via"]),
                    Constraint(type="assertion", arguments=["A.Type == 'pad'"]),
                    Constraint(type="length", min="1mm + 2mm", within_diff_pairs=True),
                ],
                severity="ignore",
            ),
            Rule(name="Empty"),
        ]
    )

    assert write_to_string(rules) == (
        "(version 1)\n"
        "\n"
        '(rule "HV"\n'
        "\t(layer outer)\n"
        "\t(condition \"A.hasNetclass('HV')\")\n"
        "\t(constraint clearance (min 1.5mm)))\n"
        "\n"
        '(rule "Keep out"\n'
        '\t(layer "F.Cu")\n'
        "\t(constraint disallow track via)\n"
        "\t(constraint assertion \"A.Type == 'pad'\")\n"
        '\t(constraint length (min "1mm + 2mm") (within_diff_pairs))\n'
        "\t(severity ignore))\n"
        "\n"
        '(rule "Empty")\n'
    )
    assert write_to_string(DesignRules(version=None)) == ""
    assert parse_design_rules(write_to_string(rules)) == rules


def test_unmodeled_clauses_round_trip_with_their_quoting() -> None:
    text = (
        "(version 1)\n"
        '(rule "CAN" (net_filter "CAN?")'
        " (constraint diff_pair_gap (min 0.2mm) (unit mm)))\n"
        "(x_future yes 007)\n"
    )
    document = _read(text)
    rule = document.model.rules[0]

    assert rule.model_extra == {"net_filter": [["CAN?"]]}
    assert rule.constraints[0].model_extra == {"unit": [[SexpSymbol("mm")]]}
    assert document.model.model_extra == {"x_future": [[SexpSymbol("yes"), 7]]}
    assert write_to_string(document) == text

    canonical = write_to_string(document.model)
    assert '(net_filter "CAN?")' in canonical
    assert "(unit mm)" in canonical
    assert "(x_future yes 007)" in canonical


def test_invalid_assignments_are_reported_before_writing() -> None:
    document = _read(SAMPLE)
    document.model.rules[0].name = 5  # type: ignore[assignment]

    with pytest.raises(ValidationError):
        write_to_string(document)


def test_json_export_and_inspect_describe_design_rules() -> None:
    document = _read(SAMPLE + '(rule x (net_filter "CAN?"))\n')

    payload = export_json_data(document)
    summary = inspect_document(document)

    assert payload["document_type"] == "design_rules"
    first = payload["document"]["rules"][0]
    assert first["name"] == "Track width, outer"
    assert first["constraints"][0]["min"] == "0.127mm"
    assert "severity" not in first
    assert payload["document"]["rules"][-1]["extensions"] == {
        "net_filter": [["CAN?"]]
    }
    assert summary["summary"] == {
        "version": 1,
        "counts": {"rules": 4, "constraints": 6},
    }


def test_cli_exports_a_design_rules_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "board.kicad_dru"
    path.write_text(SAMPLE, encoding="utf-8")

    assert main(["json", str(path), "--compact"]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["document_type"] == "design_rules"
    assert len(payload["document"]["rules"]) == 3
