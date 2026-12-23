"""Serialization of KiCad custom design rule (``.kicad_dru``) files."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from pykicad.models.design_rules import Constraint, DesignRules, Rule
from pykicad.parser.design_rules import design_rules_from_sexp, parse_design_rules_sexp
from pykicad.parser.sexp import SexpSymbol, sexp_fingerprint
from pykicad.writer.formatter import format_kicad_atom
from pykicad.writer.source import SourceStyle, rewrite_document


_BARE_LAYERS = frozenset({"inner", "outer"})


def _bare_if_possible(value: Any) -> Any:
    """Prefer a bare token, falling back to a quoted string when required."""

    if isinstance(value, str) and not isinstance(value, SexpSymbol):
        try:
            return SexpSymbol(value)
        except ValueError:
            return value
    return value


def _extras(model: BaseModel) -> list[list[Any]]:
    nodes: list[list[Any]] = []
    for keyword, occurrences in (model.model_extra or {}).items():
        if not isinstance(occurrences, list) or not all(
            isinstance(arguments, list) for arguments in occurrences
        ):
            raise TypeError(
                f"Unmodeled clause {keyword!r} must be a list holding one list of "
                "arguments per occurrence."
            )
        nodes.extend([SexpSymbol(keyword), *arguments] for arguments in occurrences)
    return nodes


def _serialize_constraint(constraint: Constraint) -> list[Any]:
    node: list[Any] = [SexpSymbol("constraint"), _bare_if_possible(constraint.type)]
    if constraint.type == "assertion":
        node.extend(constraint.arguments)
    else:
        node.extend(_bare_if_possible(argument) for argument in constraint.arguments)
    for keyword in ("min", "opt", "max"):
        value = getattr(constraint, keyword)
        if value is not None:
            node.append([SexpSymbol(keyword), _bare_if_possible(value)])
    if constraint.within_diff_pairs:
        node.append([SexpSymbol("within_diff_pairs")])
    node.extend(_extras(constraint))
    return node


def _serialize_rule(rule: Rule) -> list[Any]:
    node: list[Any] = [SexpSymbol("rule"), rule.name]
    if rule.layer is not None:
        layer = (
            _bare_if_possible(rule.layer) if rule.layer in _BARE_LAYERS else rule.layer
        )
        node.append([SexpSymbol("layer"), layer])
    if rule.condition is not None:
        node.append([SexpSymbol("condition"), rule.condition])
    node.extend(_serialize_constraint(constraint) for constraint in rule.constraints)
    if rule.severity is not None:
        node.append([SexpSymbol("severity"), _bare_if_possible(rule.severity)])
    node.extend(_extras(rule))
    return node


def serialize_design_rules_sexp(document: DesignRules) -> list[list[Any]]:
    """Return the top-level forms that represent ``document``."""

    forms: list[list[Any]] = []
    if document.version is not None:
        forms.append([SexpSymbol("version"), document.version])
    forms.extend(_serialize_rule(rule) for rule in document.rules)
    forms.extend(_extras(document))
    return forms


def _render_atom(value: Any) -> str:
    # Unmodeled clauses keep the numeric spelling they were read with.
    raw = getattr(value, "raw", None)
    if raw is not None and isinstance(value, (int, float)):
        return raw
    return format_kicad_atom(value)


def _render_compact(value: Any) -> str:
    if not isinstance(value, list):
        return _render_atom(value)
    return "(" + " ".join(_render_compact(child) for child in value) + ")"


def _render_list(
    value: list[Any], base_indent: str, indent_unit: str, newline: str
) -> str:
    """Render a rule with one clause per line, and anything else on one line.

    This follows the layout of KiCad's documentation examples, which close a
    rule on the line of its last clause.
    """

    is_rule = isinstance(value[0], SexpSymbol) and value[0] == "rule" if value else False
    if not is_rule or len(value) <= 2:
        return _render_compact(value)
    child_indent = newline + base_indent + indent_unit
    head = _render_compact(value[:2])[:-1]
    clauses = "".join(child_indent + _render_compact(child) for child in value[2:])
    return head + clauses + ")"


DESIGN_RULES_STYLE = SourceStyle(
    render_atom=_render_atom,
    render_list=_render_list,
    join_deletions=True,
    anchor_same_tag=True,
)


def format_design_rules(forms: list[list[Any]]) -> str:
    """Render top-level forms as a complete file, separated by blank lines."""

    if not forms:
        return ""
    return "\n\n".join(_render_list(form, "", "\t", "\n") for form in forms) + "\n"


def serialize_design_rules(document: DesignRules, *, source: str | None = None) -> str:
    """Serialize design rules, preserving ``source`` outside changed clauses.

    Without ``source`` the document is written in canonical form. With it,
    untouched clauses, comments, and whitespace are kept byte for byte.
    """

    if not isinstance(document, DesignRules):
        raise TypeError("serialize_design_rules expects a DesignRules model")
    # Pydantic does not validate assignments, so check the model as a whole.
    document = DesignRules.model_validate(document.model_dump(warnings=False))
    serialized = serialize_design_rules_sexp(document)
    if source is None:
        return format_design_rules(serialized)

    forms, spans = parse_design_rules_sexp(source)
    original = design_rules_from_sexp(forms, spans, source)
    rewritten = rewrite_document(
        source,
        forms,
        spans,
        serialize_design_rules_sexp(original),
        serialized,
        DESIGN_RULES_STYLE,
    )

    # Never silently drop a model change that could not be applied surgically.
    reparsed, reparsed_spans = parse_design_rules_sexp(rewritten)
    written = serialize_design_rules_sexp(
        design_rules_from_sexp(reparsed, reparsed_spans, rewritten)
    )
    if sexp_fingerprint(written) != sexp_fingerprint(serialized):
        raise ValueError(
            "Could not preserve the original source while applying every model change. "
            "Pass document.model to write_to_string() to request a canonical rewrite."
        )
    return rewritten
