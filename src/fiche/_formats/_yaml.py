"""YAML, which Markdown files have in their front matter too."""

from __future__ import annotations

import json
import re
from datetime import date, datetime
from typing import TYPE_CHECKING, Any

import yaml

from fiche._formats._base import (
    Additions,
    Document,
    Found,
    Record,
    RewriteError,
    _ended,
    _goes_first,
    _move,
    _plain,
    holder_of,
    records_in,
)

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping, Sequence


class Yaml(Document):
    suffixes = (".yaml", ".yml")
    errors = (yaml.YAMLError,)
    schemas = "yaml"

    def load(self, text: str, *, strict: bool = True) -> Any:
        return _load_yaml(text, strict)[0]

    def parse(
        self, text: str, at: str | None, body: str | None, *, strict: bool
    ) -> Iterator[Found]:
        data, root = _load_yaml(text, strict)
        if not _is_blank(data, at):
            holder = holder_of(data, at)
            lines = [node.start_mark.line + 1 for node in _record_nodes(root, at)[1]]
            yield from records_in(holder, lines)

    def rewrite(self, text: str, at: str | None, additions: Additions, order: Sequence[int]) -> str:
        result = _add_to_yaml(text, at, additions)
        return result if list(order) == sorted(order) else _move_yaml(result, at, order)

    def edit(
        self,
        text: str,
        at: str | None,
        body: str | None,
        old: Sequence[Any],
        new: Sequence[Any | None],
    ) -> str:
        # Records that go away are left as they are, and then removed as a whole
        kept = [o if n is None else n for o, n in zip(old, new, strict=True)]
        result = _edit_yaml(text, at, old, kept)
        order = [i for i, record in enumerate(new) if record is not None]
        return result if len(order) == len(new) else _move_yaml(result, at, order)

    def dump(
        self, records: Sequence[Record], at: str | None, body: str | None, *, many: bool
    ) -> str:
        column = 0 if at is None else 2
        start = _yaml_start(at)
        if many:
            items = "".join(_yaml_item(r, column) for r in records)
            return start + (items or " " * column + "[]\n")
        fields = "".join(_yaml_field(k, v, column) for k, v in records[0].items())
        return start + " " * column + fields.rstrip(" ")

    def append(self, text: str, at: str | None, records: Sequence[Record]) -> str:
        return _append_yaml(text, at, records)

    def holds_list(self, text: str, at: str | None) -> bool:
        return _is_blank(self.load(text), at) or super().holds_list(text, at)

    def has_comments(self, text: str) -> bool:
        return _yaml_has_comments(text)


class _StrictLoader(yaml.SafeLoader):
    """Refuses a field that is written twice, where PyYAML uses the last one."""

    def compose_mapping_node(self, anchor: Any) -> yaml.MappingNode:
        node = super().compose_mapping_node(anchor)
        seen = set()
        for key, _ in node.value:
            # A record may merge several others with "<<", and then replace their fields.
            if isinstance(key, yaml.ScalarNode) and key.tag != "tag:yaml.org,2002:merge":
                if (key.tag, key.value) in seen:
                    line = key.start_mark.line + 1
                    raise ValueError(f"line {line}: {key.value!r} is written twice")
                seen.add((key.tag, key.value))
        return node


# PyYAML comes without its C code on some systems. It matters for the history of a record, which
# reads every version of a file.
_FastLoader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)


def _is_blank(data: Any, at: str | None) -> bool:
    """Whether a YAML file has nothing, or only comments, where its records belong."""
    if at is not None and isinstance(data, dict) and at in data:
        data = data[at]
    return data is None


def _load_yaml(text: str, strict: bool) -> tuple[Any, yaml.Node | None]:
    """The data, and the node it was made from, which knows the lines."""
    # These are the steps of yaml.load(), which would need a second pass to find the lines.
    loader = (_StrictLoader if strict else _FastLoader)(text)
    try:
        root = loader.get_single_node()
        return (None if root is None else loader.construct_document(root)), root
    finally:
        loader.dispose()


def _yaml_has_comments(text: str) -> bool:
    end = 0
    for token in yaml.scan(text, Loader=yaml.SafeLoader):
        if "#" in text[end : token.start_mark.index]:
            return True
        end = token.end_mark.index
    return "#" in text[end:]


def _yaml_records(text: str, at: str | None) -> tuple[Any, list[Any]]:
    """The node that holds the records, and a node for each."""
    return _record_nodes(yaml.compose(text, Loader=yaml.SafeLoader), at)


def _record_nodes(root: Any, at: str | None) -> tuple[Any, list[Any]]:
    if at is not None and isinstance(root, yaml.MappingNode):
        # From the end, because fields that are merged in with "<<" are put before the own ones
        root = next(value for key, value in reversed(root.value) if key.value == at)
    return root, root.value if isinstance(root, yaml.SequenceNode) else [root]


def _add_to_yaml(text: str, at: str | None, additions: Additions) -> str:
    if not any(additions):
        return text
    _, nodes = _yaml_records(text, at)
    if nodes == [None]:  # nothing but comments
        block = "".join(_yaml_field(k, v, 0) for k, v in additions[0].items())
        return text + ("" if not text or text.endswith("\n") else "\n") + block
    # From the end, so that earlier positions stay right.
    for node, new in reversed(list(zip(nodes, additions, strict=True))):
        if not new:
            continue
        if not isinstance(node, yaml.MappingNode):
            raise RewriteError("a record is not a mapping")
        start = node.start_mark.index
        if node.flow_style:
            if text[start] != "{":
                raise RewriteError("a record uses an anchor or tag")
            fields = {
                k: f"{k}: {json.dumps(_plain(v), ensure_ascii=False)}" for k, v in new.items()
            }
            head = [f for k, f in fields.items() if _goes_first(k, new)]
            tail = [f for k, f in fields.items() if not _goes_first(k, new)]
            inside = text[start + 1 : node.end_mark.index - 1]
            parts = [*head, *([inside] if node.value else []), *tail]
            text = f"{text[: start + 1]}{', '.join(parts)}{text[node.end_mark.index - 1 :]}"
            continue
        first = node.value[0][0].start_mark
        keys = [k for k in new if _goes_first(k, new)]
        front = "".join(_yaml_field(k, new[k], first.column) for k in keys)
        rest = "".join(_yaml_field(k, v, first.column) for k, v in new.items() if k not in keys)
        if rest:
            end = _line_end(text, _last_line(text, node))
            block = " " * first.column + rest.rstrip(" ")
            text = text[:end] + ("" if text[:end].endswith("\n") else "\n") + block + text[end:]
        text = text[: first.index] + front + text[first.index :]
    return text


class _Dumper(yaml.SafeDumper):
    """Writes texts of several lines as a block, and never uses anchors."""

    # PyYAML calls it with the value
    def ignore_aliases(self, data: Any) -> bool:
        return True


def _write_text(dumper: _Dumper, value: str) -> yaml.ScalarNode:
    # PyYAML writes a block of only empty lines in a way that it can't read
    style = None if "\n" not in value else "|" if value.strip() else '"'
    return dumper.represent_scalar("tag:yaml.org,2002:str", value, style=style)


_Dumper.add_representer(str, _write_text)


def _yaml_field(name: str, value: Any, column: int, *, block: bool = False) -> str:
    """`name: value`, ending where the next field at this column can start.

    With `block`, a list has a line for each item, instead of only when it holds nested data.
    """
    if not isinstance(value, (date, datetime)):
        value = _plain(value)
    text = yaml.dump(
        {name: value},
        Dumper=_Dumper,
        default_flow_style=False if block or isinstance(value, str) else None,
        allow_unicode=True,
        width=10**9,
        sort_keys=False,
    )
    if text.startswith("{"):  # a lone field is written as {name: value}
        text = text.strip()[1:-1] + "\n"
    indent = " " * column
    return re.sub(r"\n(?=[^\n])", "\n" + indent, text) + indent


def _yaml_start(at: str | None) -> str:
    return "" if at is None else _yaml_field(at, None, 0).split(":")[0] + ":\n"


def _yaml_item(record: Mapping[str, Any], column: int) -> str:
    """A record as an item of a list."""
    fields = "".join(_yaml_field(k, v, column + 2) for k, v in record.items())
    return " " * column + "- " + (fields.rstrip(" ") or "{}\n")


def _append_yaml(text: str, at: str | None, records: Sequence[Mapping[str, Any]]) -> str:
    root, nodes = _yaml_records(text, at)
    empty = root is None or root.tag == "tag:yaml.org,2002:null"
    if empty or (isinstance(root, yaml.SequenceNode) and not root.value):
        column = 0 if at is None else 2
        items = "".join(_yaml_item(r, column) for r in records)
        if root is None:
            return _ended(text) + _yaml_start(at) + items
        before = text[: root.start_mark.index].rstrip(" ")
        after = text[root.end_mark.index :]
        return _ended(before) + items + after.lstrip(" ").removeprefix("\n")
    if not isinstance(root, yaml.SequenceNode):
        raise RewriteError("this file holds a single record, not a list")
    if root.flow_style:
        raise RewriteError("can't add to a YAML list written inside [ ]")
    # Leave a blank line before each new record if that is how the file is written.
    lines = text.split("\n")
    spaced = len(nodes) > 1 and not lines[_last_line(text, nodes[-2]) + 1].strip()
    gap = "\n" if spaced else ""
    items = "".join(gap + _yaml_item(r, root.start_mark.column) for r in records)
    end = _line_end(text, _last_line(text, nodes[-1]))
    return _ended(text[:end]) + items + text[end:]


def _edit_yaml(text: str, at: str | None, old: Any, new: Any) -> str:
    if old == new:
        return text
    root, _ = _yaml_records(text, at)
    if isinstance(old, list) and not isinstance(root, yaml.SequenceNode):
        ((old,), (new,)) = (old, new)
    # From the end, so that earlier positions stay right.
    for start, end, replacement in sorted(_yaml_edits(text, root, old, new), reverse=True):
        text = text[:start] + replacement + text[end:]
    return text


def _yaml_edits(text: str, node: Any, old: Any, new: Any) -> Iterator[tuple[int, int, str]]:
    """The (start, end, text) replacements that turn one value into another."""
    if old == new:
        return
    if isinstance(node, yaml.MappingNode) and isinstance(new, dict):
        pairs = {key.value: (key, value) for key, value in node.value}
        if len(pairs) != len(node.value) or not set(old) <= set(pairs) or not set(new) <= set(old):
            raise RewriteError("a record uses << or a repeated field")
        parts = [pairs[name] for name in old]
        kept = [name in new for name in old]
        if not all(kept):
            yield from _yaml_removals(text, node, parts, kept)
            if [old[n] for n in new] != list(new.values()):
                raise RewriteError("can't change and remove fields of a record at once")
            return
        for name, (key, value) in pairs.items():
            if value.start_mark.index < key.end_mark.index:
                if old[name] != new[name]:
                    raise RewriteError(f"{name} is an alias")
            elif new[name] == [] and old[name] and not value.flow_style:
                # The brackets may have to be on the line of the name.
                end = _line_end(text, _last_line(text, value))
                # A comment behind an item goes with it, as when the item is removed on its own.
                if re.search(r"^\s*#", text[key.end_mark.index : end], re.MULTILINE):
                    raise RewriteError(f"{name} has a comment that would be lost")
                yield key.end_mark.index, end, ": []\n"
            elif old[name] != new[name]:
                yield from _yaml_value_edits(text, node, key, value, old[name], new[name])
    elif isinstance(node, yaml.SequenceNode) and isinstance(new, list):
        if len(new) == len(old):
            for item, before, after in zip(node.value, old, new, strict=True):
                yield from _yaml_edits(text, item, before, after)
            return
        if new[: len(old)] == old:
            yield _yaml_items_after(text, node, new[len(old) :])
            return
        left = list(new)
        kept = [bool(left) and left[0] == item and left.pop(0) is not left for item in old]
        if left:
            raise RewriteError("can't change and remove items of a list at once")
        yield from _yaml_removals(text, node, [(item, item) for item in node.value], kept)
    elif isinstance(node, yaml.ScalarNode) and node.style not in ("|", ">"):
        start, end = node.start_mark.index, node.end_mark.index
        if text[start : start + 1] in ("&", "!"):
            raise RewriteError("a value uses an anchor or tag")
        # Nothing is written for an empty value, and then the name is right before it
        gap = " " if start == end else ""
        yield start, end, gap + _yaml_scalar(new, node.style)
    else:
        raise RewriteError("can't change this value")


def _yaml_value_edits(
    text: str, node: yaml.MappingNode, key: Any, value: Any, old: Any, new: Any
) -> list[tuple[int, int, str]]:
    """Change the value of a field with small edits, or else write the whole field again."""
    lines = isinstance(new, str) and "\n" in new and not node.flow_style
    try:
        edits = list(_yaml_edits(text, value, old, new))
    except RewriteError:
        whole = _yaml_whole_field(text, node, key, value, new)
        if whole is None:
            raise
        return [whole]
    # A text of several lines would get \n in it, which is hard to read
    whole = _yaml_whole_field(text, node, key, value, new) if lines else None
    return edits if whole is None else [whole]


def _yaml_whole_field(
    text: str, node: yaml.MappingNode, key: Any, value: Any, new: Any
) -> tuple[int, int, str] | None:
    """The edit that writes a field again, or None if that would lose something."""
    start, column = key.start_mark.index, key.start_mark.column
    collection = isinstance(value, yaml.CollectionNode)
    inline = node.flow_style or (collection and value.flow_style)
    end = value.end_mark.index if inline else _line_end(text, _last_line(text, value))
    own = " " * column + text[start:end]
    linked = (yaml.AnchorToken, yaml.AliasToken, yaml.TagToken)
    if any(isinstance(t, linked) for t in yaml.scan(own, Loader=yaml.SafeLoader)):
        return None
    # The scanner takes a comment behind the sign of a block of text as a part of it
    sign = isinstance(value, yaml.ScalarNode) and value.style in ("|", ">")
    if _yaml_has_comments(own) or (sign and "#" in own.partition("\n")[0]):
        return None
    if inline:
        return value.start_mark.index, end, _yaml_scalar(new, None)
    field = _yaml_field(key.value, new, column, block=collection).rstrip(" ")
    if isinstance(new, list) and isinstance(value, yaml.SequenceNode):
        # Items may be further to the right than the name, or right below it
        shift = " " * (value.start_mark.column - column)
        field = re.sub(r"\n(?=[^\n])", "\n" + shift, field)
    return start, end, field


def _yaml_items_after(text: str, node: yaml.SequenceNode, items: Sequence[Any]) -> Any:
    """The edit that adds items at the end of a list."""
    if node.flow_style:
        if text[node.start_mark.index] != "[":
            raise RewriteError("a list uses an anchor or tag")
        place = node.value[-1].end_mark.index if node.value else node.start_mark.index + 1
        added = ", ".join(_yaml_scalar(item, None) for item in items)
        return place, place, f", {added}" if node.value else added
    place = _line_end(text, _last_line(text, node))
    indent = " " * node.start_mark.column
    lines = "".join(f"{indent}- {_yaml_scalar(item, None)}\n" for item in items)
    return place, place, lines if text[:place].endswith("\n") else "\n" + lines


def _yaml_scalar(value: Any, style: str | None) -> str:
    if isinstance(value, str) and style == '"':
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, str) and style == "'" and "\n" not in value:
        return "'" + value.replace("'", "''") + "'"
    if not isinstance(value, (date, datetime)):
        value = _plain(value)
    # Written as in [a, b], which is right outside of brackets too.
    text = yaml.dump(
        [value],
        Dumper=_Dumper,
        default_flow_style=True,
        allow_unicode=True,
        width=10**9,
        sort_keys=False,
    )
    return text.strip()[1:-1]


def _yaml_removals(
    text: str, node: Any, parts: Sequence[tuple[Any, Any]], kept: Sequence[bool]
) -> Iterator[tuple[int, int, str]]:
    """Remove some fields of a mapping, or items of a list, given as (first, last) nodes."""
    if any(last.end_mark.index < first.start_mark.index for first, last in parts):
        raise RewriteError("a record uses an alias")
    start, end = node.start_mark.index, node.end_mark.index
    if node.flow_style:
        if text[start] not in "[{" or "#" in text[start:end]:
            raise RewriteError("a record uses an anchor, tag or # sign")
        left = [
            text[first.start_mark.index : last.end_mark.index]
            for (first, last), keep in zip(parts, kept, strict=True)
            if keep
        ]
        yield start, end, text[start] + ", ".join(left) + text[end - 1]
        return
    if not any(kept):
        raise RewriteError("nothing would be left of a value")
    for i, ((first, last), keep) in enumerate(zip(parts, kept, strict=True)):
        if keep:
            continue
        begin = first.start_mark.index
        line = begin - first.start_mark.column
        stop = _line_end(text, _last_line(text, last))
        before = text[line:begin].strip()
        if before == "" or (isinstance(node, yaml.SequenceNode) and before == "-"):
            yield line, stop, ""
        else:  # the first field, after the dash of its record
            following = next((p[0] for p, k in zip(parts[i:], kept[i:], strict=True) if k), None)
            if following is None or following is not parts[min(i + 1, len(parts) - 1)][0]:
                raise RewriteError("can't remove these fields")
            following_start = following.start_mark.index
            if text[stop:following_start].strip():
                raise RewriteError("a comment would lose its place")
            yield begin, following_start, ""


def _last_line(text: str, node: Any) -> int:
    """The line on which a node's text ends, not counting comments or blank lines after it."""
    while isinstance(node, yaml.CollectionNode) and not node.flow_style and node.value:
        last = node.value[-1]
        if isinstance(last, tuple):
            if last[1].start_mark.index < last[0].start_mark.index:
                raise RewriteError("the last field of a record is an alias")
            last = last[1]
        node = last
    line: int = node.end_mark.line
    if isinstance(node, yaml.ScalarNode) and node.style in ("|", ">"):
        lines = text.split("\n")
        line -= 1 if node.end_mark.column == 0 or line >= len(lines) else 0
        while line > node.start_mark.line and not lines[line].strip():
            line -= 1
    return line


def _line_end(text: str, line: int) -> int:
    """The index just after a line, including its line break if it has one."""
    index = 0
    for _ in range(line + 1):
        found = text.find("\n", index)
        if found < 0:
            return len(text)
        index = found + 1
    return index


def _move_yaml(text: str, at: str | None, order: Sequence[int]) -> str:
    if not text.endswith("\n"):
        text += "\n"  # the last record may end up elsewhere
    root, nodes = _yaml_records(text, at)
    if root.flow_style:
        raise RewriteError("can't reorder or remove records of a YAML list written inside [ ]")
    lines = text.split("\n")
    dash = root.start_mark.column
    starts = []
    for node in nodes:
        line = node.start_mark.line
        while not (lines[line][:dash].strip() == "" and lines[line][dash : dash + 1] == "-"):
            line -= 1
        starts.append(line)
    empty = "" if order else ("[]" if at is None else " " * (dash + 2) + "[]")
    return _move(lines, starts, _last_line(text, nodes[-1]) + 1, order, empty)
