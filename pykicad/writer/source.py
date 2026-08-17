"""Source-preserving updates for parsed S-expression documents."""

from __future__ import annotations

from dataclasses import dataclass
import difflib
import re
from typing import Any

from pykicad.parser.sexp import parse_sexp
from pykicad.writer.formatter import format_kicad_atom, format_kicad_sexp


@dataclass
class _SourceNode:
    value: Any
    start: int
    end: int
    children: list["_SourceNode"]


@dataclass(frozen=True)
class _Span:
    start: int
    end: int
    children: tuple["_Span", ...] = ()


@dataclass(frozen=True)
class _Patch:
    start: int
    end: int
    replacement: str


def _parse_spans(source: str) -> _Span:
    index = 0

    def skip_whitespace() -> None:
        nonlocal index
        while index < len(source) and source[index].isspace():
            index += 1

    def parse_node() -> _Span:
        nonlocal index
        skip_whitespace()
        if index >= len(source):
            raise ValueError("Expected an S-expression node")

        start = index
        if source[index] == "(":
            index += 1
            children: list[_Span] = []
            while True:
                skip_whitespace()
                if index >= len(source):
                    raise ValueError("Unclosed '(' in S-expression")
                if source[index] == ")":
                    index += 1
                    return _Span(start, index, tuple(children))
                children.append(parse_node())

        if source[index] in {'"', "'"}:
            quote = source[index]
            index += 1
            while index < len(source):
                if source[index] == "\\" and index + 1 < len(source):
                    index += 2
                    continue
                if source[index] == quote:
                    index += 1
                    return _Span(start, index)
                index += 1
            raise ValueError("Unclosed quote in S-expression")

        while (
            index < len(source)
            and not source[index].isspace()
            and source[index] not in "()"
        ):
            index += 1
        if index == start:
            raise ValueError(f"Unexpected {source[index]!r} in S-expression")
        return _Span(start, index)

    root = parse_node()
    skip_whitespace()
    if index != len(source):
        raise ValueError("Expected exactly one document S-expression")
    return root


def _attach_values(value: Any, span: _Span) -> _SourceNode:
    if isinstance(value, list):
        if len(value) != len(span.children):
            raise ValueError("Source spans do not match the parsed S-expression")
        children = [
            _attach_values(child_value, child_span)
            for child_value, child_span in zip(value, span.children)
        ]
    else:
        if span.children:
            raise ValueError("Atom unexpectedly has child source spans")
        children = []
    return _SourceNode(value=value, start=span.start, end=span.end, children=children)


def _fingerprint(value: Any) -> Any:
    if isinstance(value, list):
        return tuple(_fingerprint(child) for child in value)
    # Numeric atom subclasses intentionally compare by value here. Source spelling
    # alone is not a model change and must not cause a rewrite.
    return value


def _tag(value: Any) -> str | None:
    if isinstance(value, list) and value and isinstance(value[0], str):
        return str(value[0])
    return None


def _map_old_children(
    old_children: list[Any], source_node: _SourceNode
) -> dict[int, _SourceNode]:
    source_atoms = [
        child for child in source_node.children if not isinstance(child.value, list)
    ]
    source_lists: dict[str | None, list[_SourceNode]] = {}
    for child in source_node.children:
        if isinstance(child.value, list):
            source_lists.setdefault(_tag(child.value), []).append(child)

    atom_index = 0
    list_indexes: dict[str | None, int] = {}
    result: dict[int, _SourceNode] = {}
    for index, child in enumerate(old_children):
        if not isinstance(child, list):
            if atom_index < len(source_atoms):
                result[index] = source_atoms[atom_index]
            atom_index += 1
            continue

        tag = _tag(child)
        occurrence = list_indexes.get(tag, 0)
        candidates = source_lists.get(tag, [])
        if occurrence < len(candidates):
            result[index] = candidates[occurrence]
        list_indexes[tag] = occurrence + 1
    return result


def _newline(source: str) -> str:
    return "\r\n" if "\r\n" in source else "\n"


def _line_indent(source: str, position: int) -> str:
    line_start = max(source.rfind("\n", 0, position), source.rfind("\r", 0, position))
    prefix = source[line_start + 1 : position]
    return prefix if not prefix.strip() else ""


def _dominant_indent_unit(source: str) -> str:
    indentation_counts: dict[str, int] = {}
    for line in source.splitlines():
        match = re.match(r"([ \t]+)\(", line)
        if match is not None:
            indentation = match.group(1)
            indentation_counts[indentation] = indentation_counts.get(indentation, 0) + 1
    if not indentation_counts:
        return "\t"

    dominant = max(
        indentation_counts,
        key=lambda indentation: indentation_counts[indentation],
    )
    if set(dominant) == {"\t"}:
        return "\t"
    if set(dominant) == {" "}:
        widths = [
            len(indentation)
            for indentation in indentation_counts
            if set(indentation) == {" "}
        ]
        return " " * min(widths)
    return "\t"


def _indent_unit(source: str, parent: _SourceNode) -> str:
    parent_indent = _line_indent(source, parent.start)
    for child in parent.children[1:]:
        child_indent = _line_indent(source, child.start)
        if child_indent.startswith(parent_indent) and len(child_indent) > len(
            parent_indent
        ):
            return child_indent[len(parent_indent) :]

    # Empty and inline parents have no child indentation to inspect. Prefer the
    # smallest indentation step used elsewhere beneath the same base indent,
    # then fall back to the document's dominant leading whitespace style.
    candidates: list[str] = []
    for line in source.splitlines():
        match = re.match(r"([ \t]+)\(", line)
        if match is None:
            continue
        indentation = match.group(1)
        if indentation.startswith(parent_indent) and len(indentation) > len(
            parent_indent
        ):
            candidates.append(indentation[len(parent_indent) :])
    if candidates:
        return min(candidates, key=len)
    return _dominant_indent_unit(source)


def _render(
    value: Any,
    source: str,
    base_indent: str,
    *,
    indent_unit: str | None = None,
) -> str:
    if not isinstance(value, list):
        return format_kicad_atom(value)

    return format_kicad_sexp(
        value,
        indent_unit=indent_unit or _dominant_indent_unit(source),
        newline=_newline(source),
        base_indent=base_indent,
    )


def _whole_line_deletion(source: str, node: _SourceNode) -> tuple[int, int]:
    line_start = (
        max(source.rfind("\n", 0, node.start), source.rfind("\r", 0, node.start)) + 1
    )
    newline_start = source.find("\n", node.end)
    if newline_start < 0:
        newline_start = len(source)
    before = source[line_start : node.start]
    after = source[node.end : newline_start]
    if not before.strip() and not after.strip():
        return line_start, min(newline_start + 1, len(source))
    return node.start, node.end


def _compatible(old: Any, new: Any) -> bool:
    if isinstance(old, list) and isinstance(new, list):
        return _tag(old) == _tag(new)
    return not isinstance(old, list) and not isinstance(new, list)


def _insert_patch(
    values: list[Any],
    *,
    old_index: int,
    old_map: dict[int, _SourceNode],
    parent: _SourceNode,
    source: str,
) -> _Patch:
    newline = _newline(source)
    parent_indent = _line_indent(source, parent.start)
    indent_unit = _indent_unit(source, parent)
    child_indent = parent_indent + indent_unit

    previous = next(
        (old_map[index] for index in range(old_index - 1, -1, -1) if index in old_map),
        None,
    )
    following = next(
        (
            old_map[index]
            for index in range(old_index, max(old_map, default=-1) + 1)
            if index in old_map
        ),
        None,
    )

    if all(not isinstance(value, list) for value in values):
        position = previous.end if previous is not None else parent.end - 1
        rendered = "".join(f" {_render(value, source, '')}" for value in values)
        return _Patch(position, position, rendered)

    rendered = (newline + child_indent).join(
        _render(value, source, child_indent, indent_unit=indent_unit)
        for value in values
    )
    if following is not None:
        return _Patch(
            following.start, following.start, rendered + newline + child_indent
        )
    if previous is not None:
        return _Patch(previous.end, previous.end, newline + child_indent + rendered)

    # An empty inline list has no safe insertion boundary that retains its shape.
    return _Patch(
        parent.start,
        parent.end,
        _render(
            [parent.value[0], *values],
            source,
            parent_indent,
            indent_unit=indent_unit,
        ),
    )


def _collect_patches(
    old: Any,
    new: Any,
    source_node: _SourceNode,
    source: str,
    patches: list[_Patch],
) -> None:
    if _fingerprint(old) == _fingerprint(new):
        return
    if not _compatible(old, new):
        patches.append(
            _Patch(
                source_node.start,
                source_node.end,
                _render(
                    new,
                    source,
                    _line_indent(source, source_node.start),
                    indent_unit=_indent_unit(source, source_node),
                ),
            )
        )
        return
    if not isinstance(old, list):
        patches.append(
            _Patch(source_node.start, source_node.end, _render(new, source, ""))
        )
        return

    old_map = _map_old_children(old, source_node)
    matcher = difflib.SequenceMatcher(
        None,
        [_fingerprint(value) for value in old],
        [_fingerprint(value) for value in new],
        autojunk=False,
    )
    for operation, old_start, old_end, new_start, new_end in matcher.get_opcodes():
        if operation == "equal":
            continue
        old_values = old[old_start:old_end]
        new_values = new[new_start:new_end]

        if operation == "replace" and len(old_values) == len(new_values):
            for offset, (old_value, new_value) in enumerate(
                zip(old_values, new_values)
            ):
                source_child = old_map.get(old_start + offset)
                if source_child is None:
                    patches.append(
                        _insert_patch(
                            [new_value],
                            old_index=old_start + offset,
                            old_map=old_map,
                            parent=source_node,
                            source=source,
                        )
                    )
                else:
                    _collect_patches(
                        old_value, new_value, source_child, source, patches
                    )
            continue

        if operation in {"delete", "replace"}:
            for old_index in range(old_start, old_end):
                source_child = old_map.get(old_index)
                if source_child is not None:
                    start, end = _whole_line_deletion(source, source_child)
                    patches.append(_Patch(start, end, ""))
        if operation in {"insert", "replace"} and new_values:
            patches.append(
                _insert_patch(
                    new_values,
                    old_index=old_start,
                    old_map=old_map,
                    parent=source_node,
                    source=source,
                )
            )


def rewrite_source(source: str, old: list[Any], new: list[Any]) -> str:
    """Rewrite only source nodes whose serialized values changed.

    The old and new trees come from the structured writer, while ``source`` is
    parsed separately with byte offsets. Comparing the two structured trees
    keeps formatter differences in the original source out of the change set.
    """

    source_tree = _attach_values(parse_sexp(source), _parse_spans(source))
    patches: list[_Patch] = []
    _collect_patches(old, new, source_tree, source, patches)
    if not patches:
        return source

    patches.sort(key=lambda patch: (patch.start, patch.end))
    for previous, current in zip(patches, patches[1:]):
        if current.start < previous.end:
            raise ValueError("Source-preserving rewrite produced overlapping patches")

    output = source
    for patch in reversed(patches):
        output = output[: patch.start] + patch.replacement + output[patch.end :]
    return output
