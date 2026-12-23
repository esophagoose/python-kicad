"""Source-preserving updates for parsed S-expression documents."""

from __future__ import annotations

from dataclasses import dataclass
import difflib
import re
from typing import Any, Callable, Iterator

from pykicad.parser.sexp import SourceSpan, parse_sexp, sexp_fingerprint
from pykicad.writer.formatter import format_kicad_atom, format_kicad_sexp


@dataclass
class _SourceNode:
    value: Any
    start: int
    end: int
    children: list["_SourceNode"]
    # A document node stands for a whole file of top-level forms rather than
    # for one parenthesized list.
    document: bool = False


@dataclass(frozen=True)
class _Patch:
    start: int
    end: int
    replacement: str


@dataclass(frozen=True)
class SourceStyle:
    """How a source-preserving rewrite renders and removes content.

    ``render_list`` receives the value, the indentation of the line it starts
    on, one indentation step, and the newline to use.
    """

    render_atom: Callable[[Any], str]
    render_list: Callable[[list[Any], str, str, str], str]
    # Delete a node together with the whitespace separating it from the
    # nearest surviving earlier sibling, so a closing parenthesis that followed
    # it moves up instead of being left on a line of its own.
    join_deletions: bool = False
    # Insert a tagged list next to existing siblings with the same tag. This
    # keeps repeated clauses in order when serialized order differs from
    # source order, and suits formats whose collections each use one tag.
    anchor_same_tag: bool = False


PCB_STYLE = SourceStyle(
    render_atom=format_kicad_atom,
    render_list=lambda value, base_indent, indent_unit, newline: format_kicad_sexp(
        value,
        indent_unit=indent_unit,
        newline=newline,
        base_indent=base_indent,
    ),
)


def _parse_spans(source: str) -> SourceSpan:
    index = 0

    def skip_whitespace() -> None:
        nonlocal index
        while index < len(source) and source[index].isspace():
            index += 1

    def parse_node() -> SourceSpan:
        nonlocal index
        skip_whitespace()
        if index >= len(source):
            raise ValueError("Expected an S-expression node")

        start = index
        if source[index] == "(":
            index += 1
            children: list[SourceSpan] = []
            while True:
                skip_whitespace()
                if index >= len(source):
                    raise ValueError("Unclosed '(' in S-expression")
                if source[index] == ")":
                    index += 1
                    return SourceSpan(start, index, tuple(children))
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
                    return SourceSpan(start, index)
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
        return SourceSpan(start, index)

    root = parse_node()
    skip_whitespace()
    if index != len(source):
        raise ValueError("Expected exactly one document S-expression")
    return root


def _attach_values(value: Any, span: SourceSpan) -> _SourceNode:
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
    style: SourceStyle,
    *,
    indent_unit: str | None = None,
) -> str:
    if not isinstance(value, list):
        return style.render_atom(value)

    return style.render_list(
        value,
        base_indent,
        indent_unit or _dominant_indent_unit(source),
        _newline(source),
    )


def _line_start(source: str, position: int) -> int:
    return max(source.rfind("\n", 0, position), source.rfind("\r", 0, position)) + 1


def _after_blank_line(source: str, line_start: int, position: int) -> int:
    """Extend a document-level deletion over one now-redundant blank line.

    Only a following blank line is taken, and only when the deleted block was
    itself preceded by a blank line or the start of the file, so removing a
    form between two gaps leaves one gap.
    """

    if line_start > 0:
        previous_start = source.rfind("\n", 0, line_start - 1) + 1
        if source[previous_start : line_start - 1].strip():
            return position
    newline = source.find("\n", position)
    if newline < 0 or source[position:newline].strip():
        return position
    return newline + 1


def _join_start(
    source: str, parent: _SourceNode, node: _SourceNode, deleted: set[int]
) -> int | None:
    """Where deleting ``node`` may start so that what followed it moves up.

    That is the end of the nearest surviving earlier sibling, provided only
    whitespace and other deleted siblings separate the two. Comments or other
    text in between prevent the join.
    """

    position = next(
        index for index, child in enumerate(parent.children) if child is node
    )
    gap_end = node.start
    for sibling in reversed(parent.children[:position]):
        if source[sibling.end : gap_end].strip():
            return None
        if id(sibling) not in deleted:
            return sibling.end
        gap_end = sibling.start
    return None


def _deletion_range(
    source: str,
    parent: _SourceNode,
    node: _SourceNode,
    style: SourceStyle,
    deleted: set[int],
) -> tuple[int, int]:
    """The source range to remove for ``node``.

    ``deleted`` holds the ids of every sibling removed by the same rewrite.
    """

    line_start = _line_start(source, node.start)
    newline_start = source.find("\n", node.end)
    if newline_start < 0:
        newline_start = len(source)
    before = source[line_start : node.start]
    after = source[node.end : newline_start]
    if not before.strip() and not after.strip():
        end = min(newline_start + 1, len(source))
        if parent.document:
            end = _after_blank_line(source, line_start, end)
        return line_start, end

    if style.join_deletions:
        join_start = _join_start(source, parent, node, deleted)
        if join_start is not None:
            return join_start, node.end
    return node.start, node.end


def _compatible(old: Any, new: Any) -> bool:
    if isinstance(old, list) and isinstance(new, list):
        return _tag(old) == _tag(new)
    return not isinstance(old, list) and not isinstance(new, list)


@dataclass
class _Siblings:
    """What insertions into one parent may anchor to or reuse."""

    # Old children that survive the edit, by their index in the old tree.
    anchors: dict[int, _SourceNode]
    # Deleted old children by fingerprint. An inserted value equal to one of
    # them is a move, and keeps its source text, comments included.
    moved: dict[Any, list[_SourceNode]]


def _insertion_anchors(
    values: list[Any], old_start: int, siblings: _Siblings, style: SourceStyle
) -> tuple[_SourceNode | None, _SourceNode | None]:
    """Find the surviving siblings to insert after or before."""

    anchors = siblings.anchors
    before = [index for index in anchors if index < old_start]
    after = [index for index in anchors if index >= old_start]
    tag = _tag(values[0])
    if style.anchor_same_tag and tag is not None:
        same_before = [index for index in before if _tag(anchors[index].value) == tag]
        if same_before:
            return anchors[max(same_before)], None
        same_after = [index for index in after if _tag(anchors[index].value) == tag]
        if same_after:
            return None, anchors[min(same_after)]
    previous = anchors[max(before)] if before else None
    following = anchors[min(after)] if after else None
    return previous, following


def _render_inserted(
    value: Any,
    source: str,
    base_indent: str,
    style: SourceStyle,
    siblings: _Siblings,
    *,
    indent_unit: str,
) -> str:
    if isinstance(value, list):
        moved = siblings.moved.get(sexp_fingerprint(value))
        if moved:
            node = moved.pop(0)
            return source[node.start : node.end]
    return _render(value, source, base_indent, style, indent_unit=indent_unit)


def _document_insert_patch(
    values: list[Any],
    *,
    previous: _SourceNode | None,
    following: _SourceNode | None,
    parent: _SourceNode,
    source: str,
    style: SourceStyle,
    siblings: _Siblings,
) -> _Patch:
    """Insert top-level forms, separating them from their neighbours by a gap.

    Forms go after the preceding form when there is one, so comments written
    above the following form stay attached to it.
    """

    newline = _newline(source)
    gap = newline * 2
    indent_unit = _indent_unit(source, parent)
    rendered = gap.join(
        _render_inserted(value, source, "", style, siblings, indent_unit=indent_unit)
        for value in values
    )
    if previous is not None:
        return _Patch(previous.end, previous.end, gap + rendered)
    if following is not None:
        return _Patch(following.start, following.start, rendered + gap)
    if not source.strip():
        return _Patch(0, len(source), rendered + newline)
    separator = newline if source.endswith("\n") else gap
    return _Patch(len(source), len(source), separator + rendered + newline)


def _insert_patch(
    values: list[Any],
    *,
    old_start: int,
    siblings: _Siblings,
    parent: _SourceNode,
    source: str,
    style: SourceStyle,
) -> _Patch:
    """Insert ``values`` where old child ``old_start`` was or would be."""

    previous, following = _insertion_anchors(values, old_start, siblings, style)
    if parent.document:
        return _document_insert_patch(
            values,
            previous=previous,
            following=following,
            parent=parent,
            source=source,
            style=style,
            siblings=siblings,
        )

    newline = _newline(source)
    parent_indent = _line_indent(source, parent.start)
    indent_unit = _indent_unit(source, parent)
    child_indent = parent_indent + indent_unit

    if all(not isinstance(value, list) for value in values):
        position = previous.end if previous is not None else parent.end - 1
        rendered = "".join(f" {_render(value, source, '', style)}" for value in values)
        return _Patch(position, position, rendered)

    rendered = (newline + child_indent).join(
        _render_inserted(
            value, source, child_indent, style, siblings, indent_unit=indent_unit
        )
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
            style,
            indent_unit=indent_unit,
        ),
    )


def _identity(value: Any) -> Any:
    """A coarse key that survives edits inside a node, such as a rule's name."""

    if not isinstance(value, list):
        return sexp_fingerprint(value)
    first = value[1] if len(value) > 1 and not isinstance(value[1], list) else None
    return _tag(value), sexp_fingerprint(first)


def _child_opcodes(
    old: list[Any], new: list[Any]
) -> Iterator[tuple[str, int, int, int, int]]:
    """Diff children exactly, then align changed runs by identity.

    A run in which some children were edited and others removed would
    otherwise be replaced wholesale, losing the source formatting and comments
    of the edited children. Children with matching identities are reported as
    equal-length replacements so that they are patched in place.
    """

    matcher = difflib.SequenceMatcher(
        None,
        [sexp_fingerprint(value) for value in old],
        [sexp_fingerprint(value) for value in new],
        autojunk=False,
    )
    for operation, old_start, old_end, new_start, new_end in matcher.get_opcodes():
        if operation != "replace" or old_end - old_start == new_end - new_start:
            yield operation, old_start, old_end, new_start, new_end
            continue
        aligner = difflib.SequenceMatcher(
            None,
            [_identity(value) for value in old[old_start:old_end]],
            [_identity(value) for value in new[new_start:new_end]],
            autojunk=False,
        )
        for sub_operation, sub_old_start, sub_old_end, sub_new_start, sub_new_end in (
            aligner.get_opcodes()
        ):
            run = (
                old_start + sub_old_start,
                old_start + sub_old_end,
                new_start + sub_new_start,
                new_start + sub_new_end,
            )
            if (
                sub_operation == "replace"
                and sub_old_end - sub_old_start != sub_new_end - sub_new_start
            ):
                yield from _align_by_similarity(old, new, *run)
            else:
                yield ("replace" if sub_operation == "equal" else sub_operation, *run)


# Pairing by similarity compares every old child with every new one, so it is
# reserved for the small runs left over after exact and identity matching.
_MAX_SIMILARITY_COMPARISONS = 400
_MAX_SIMILARITY_ATOMS = 5000
_MIN_SIMILARITY = 0.5


def _atoms(value: Any) -> list[Any]:
    if not isinstance(value, list):
        return [sexp_fingerprint(value)]
    return [atom for child in value for atom in _atoms(child)]


def _content(value: Any) -> list[Any]:
    """The atoms that distinguish a list from others with the same tag."""

    return _atoms(value)[1:] if _tag(value) is not None else _atoms(value)


def _align_by_similarity(
    old: list[Any],
    new: list[Any],
    old_start: int,
    old_end: int,
    new_start: int,
    new_end: int,
) -> Iterator[tuple[str, int, int, int, int]]:
    """Pair edited children in a run of unequal length by their content.

    An order-preserving alignment maximizes the total similarity of paired
    children. Paired children are patched in place; the rest are deleted or
    inserted.
    """

    old_values = old[old_start:old_end]
    new_values = new[new_start:new_end]
    old_count = len(old_values)
    new_count = len(new_values)
    if old_count * new_count > _MAX_SIMILARITY_COMPARISONS:
        yield "replace", old_start, old_end, new_start, new_end
        return
    old_contents = [_content(value) for value in old_values]
    new_contents = [_content(value) for value in new_values]
    if sum(map(len, old_contents + new_contents)) > _MAX_SIMILARITY_ATOMS:
        yield "replace", old_start, old_end, new_start, new_end
        return

    def similarity(i: int, j: int) -> float:
        old_value, new_value = old_values[i], new_values[j]
        if not isinstance(old_value, list) or not _compatible(old_value, new_value):
            return 0.0
        return difflib.SequenceMatcher(
            None, old_contents[i], new_contents[j], autojunk=False
        ).ratio()

    scores = [[similarity(i, j) for j in range(new_count)] for i in range(old_count)]
    best = [[0.0] * (new_count + 1) for _ in range(old_count + 1)]
    for i in range(old_count - 1, -1, -1):
        for j in range(new_count - 1, -1, -1):
            best[i][j] = max(best[i + 1][j], best[i][j + 1])
            if scores[i][j] >= _MIN_SIMILARITY:
                best[i][j] = max(best[i][j], best[i + 1][j + 1] + scores[i][j])

    i = j = 0
    while i < old_count or j < new_count:
        old_index = old_start + i
        new_index = new_start + j
        paired = (
            i < old_count
            and j < new_count
            and scores[i][j] >= _MIN_SIMILARITY
            and best[i][j] == best[i + 1][j + 1] + scores[i][j]
        )
        if paired:
            yield "replace", old_index, old_index + 1, new_index, new_index + 1
            i += 1
            j += 1
        elif i < old_count and (j == new_count or best[i][j] == best[i + 1][j]):
            yield "delete", old_index, old_index + 1, new_index, new_index
            i += 1
        else:
            yield "insert", old_index, old_index, new_index, new_index + 1
            j += 1


def _collect_patches(
    old: Any,
    new: Any,
    source_node: _SourceNode,
    source: str,
    patches: list[_Patch],
    style: SourceStyle,
) -> None:
    if sexp_fingerprint(old) == sexp_fingerprint(new):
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
                    style,
                    indent_unit=_indent_unit(source, source_node),
                ),
            )
        )
        return
    if not isinstance(old, list):
        patches.append(
            _Patch(source_node.start, source_node.end, _render(new, source, "", style))
        )
        return

    old_map = _map_old_children(old, source_node)
    opcodes = list(_child_opcodes(old, new))
    deleted = {
        index
        for operation, old_start, old_end, new_start, new_end in opcodes
        if operation == "delete"
        or (operation == "replace" and old_end - old_start != new_end - new_start)
        for index in range(old_start, old_end)
    }
    siblings = _Siblings(
        anchors={
            index: node for index, node in old_map.items() if index not in deleted
        },
        moved={},
    )
    deleted_nodes = {id(old_map[index]) for index in deleted & old_map.keys()}
    for index in sorted(deleted & old_map.keys()):
        siblings.moved.setdefault(sexp_fingerprint(old[index]), []).append(
            old_map[index]
        )

    for operation, old_start, old_end, new_start, new_end in opcodes:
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
                            old_start=old_start + offset,
                            siblings=siblings,
                            parent=source_node,
                            source=source,
                            style=style,
                        )
                    )
                else:
                    _collect_patches(
                        old_value, new_value, source_child, source, patches, style
                    )
            continue

        if operation in {"delete", "replace"}:
            for old_index in range(old_start, old_end):
                source_child = old_map.get(old_index)
                if source_child is not None:
                    start, end = _deletion_range(
                        source, source_node, source_child, style, deleted_nodes
                    )
                    patches.append(_Patch(start, end, ""))
        if operation in {"insert", "replace"} and new_values:
            patches.append(
                _insert_patch(
                    new_values,
                    old_start=old_start,
                    siblings=siblings,
                    parent=source_node,
                    source=source,
                    style=style,
                )
            )


def _apply_patches(source: str, patches: list[_Patch]) -> str:
    if not patches:
        return source

    patches.sort(key=lambda patch: (patch.start, patch.end))
    merged = [patches[0]]
    for current in patches[1:]:
        previous = merged[-1]
        if current.start < previous.end:
            # Adjacent deletions can claim the same separating whitespace.
            if previous.replacement or current.replacement:
                raise ValueError(
                    "Source-preserving rewrite produced overlapping patches"
                )
            merged[-1] = _Patch(previous.start, max(previous.end, current.end), "")
            continue
        merged.append(current)

    output = source
    for patch in reversed(merged):
        output = output[: patch.start] + patch.replacement + output[patch.end :]
    return output


def rewrite_source(source: str, old: list[Any], new: list[Any]) -> str:
    """Rewrite only source nodes whose serialized values changed.

    The old and new trees come from the structured writer, while ``source`` is
    parsed separately with byte offsets. Comparing the two structured trees
    keeps formatter differences in the original source out of the change set.
    """

    source_tree = _attach_values(parse_sexp(source), _parse_spans(source))
    patches: list[_Patch] = []
    _collect_patches(old, new, source_tree, source, patches, PCB_STYLE)
    return _apply_patches(source, patches)


def rewrite_document(
    source: str,
    forms: list[Any],
    spans: SourceSpan,
    old: list[Any],
    new: list[Any],
    style: SourceStyle,
) -> str:
    """Rewrite a document made of several top-level forms.

    ``forms`` and ``spans`` describe ``source`` as parsed by its own reader,
    which may skip comments or other syntax the generic reader rejects. ``old``
    and ``new`` are the serialized forms before and after the change.
    """

    source_tree = _attach_values(forms, spans)
    source_tree.document = True
    patches: list[_Patch] = []
    _collect_patches(old, new, source_tree, source, patches, style)
    return _apply_patches(source, patches)
