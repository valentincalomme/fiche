"""YAML, which Markdown files have in their front matter too."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date, datetime
from functools import lru_cache
from itertools import starmap
from typing import TYPE_CHECKING, Any, TypeAlias

import yaml

from fiche._formats.base import Format, Settings, register
from fiche._formats.documents import DocumentLayout, Loader
from fiche._formats.parts import CommentFinder, Editor, FieldAdder, ListEditor, Parser, Writer
from fiche._formats.records import Additions, Found, RawRecord, RewriteError, Value
from fiche._formats.tools import ended, goes_first, holder_of, move_blocks, plain, records_in

if TYPE_CHECKING:
    from collections.abc import Collection, Iterable, Iterator, Mapping, MutableSet, Sequence

# The start and end of a part of a text, and what takes its place
Edit: TypeAlias = tuple[int, int, str]

LINE_BREAK = re.compile(r"\n")
LINE_BREAK_BEFORE_TEXT = re.compile(r"\n(?=[^\n])")
COMMENT_LINE = re.compile(r"^\s*#", re.MULTILINE)


@dataclass(frozen=True)
class YamlLoader(Loader):
    strict: bool

    def load(self, text: str) -> Value:
        return load_yaml(text, self.strict)[0]


@dataclass(frozen=True)
class YamlParser(Parser):
    """Knows the line of each record, unlike a parser that only has the value of the file."""

    at: str | None
    strict: bool

    def parse(self, text: str) -> Iterator[Found]:
        data, root = load_yaml(text, self.strict)
        if not _is_blank(data, self.at):
            holder = holder_of(data, self.at)
            lines = [node.start_mark.line + 1 for node in _record_nodes(root, self.at)[1]]
            yield from records_in(holder, lines)


@dataclass(frozen=True)
class YamlEditor(Editor):
    at: str | None
    parser: Parser

    def change(self, text: str, changed: Mapping[int, RawRecord]) -> str:
        old = [found.raw for found in self.parser.parse(text)]
        return edit_yaml(text, self.at, old, list(starmap(changed.get, enumerate(old))))


@dataclass(frozen=True)
class YamlWriter(Writer):
    at: str | None

    def write(self, record: RawRecord) -> str:
        column = 0 if self.at is None else 2
        fields = "".join(yaml_field(k, v, column) for k, v in record.items())
        return _yaml_start(self.at) + " " * column + fields.rstrip(" ")


@dataclass(frozen=True)
class YamlList(ListEditor):
    at: str | None

    def write(self, records: Iterable[RawRecord]) -> str:
        column = 0 if self.at is None else 2
        items = "".join(_yaml_item(r, column) for r in records)
        return _yaml_start(self.at) + (items or " " * column + "[]\n")

    def append(self, text: str, records: Iterable[RawRecord]) -> str:
        return _append_yaml(text, self.at, records)

    def arrange(self, text: str, order: Collection[int]) -> str:
        return _move_yaml(text, self.at, order)


@dataclass(frozen=True)
class YamlFieldAdder(FieldAdder):
    at: str | None

    def add(self, text: str, additions: Additions) -> str:
        return add_to_yaml(text, self.at, additions)


class YamlComments(CommentFinder):
    def has_comments(self, text: str) -> bool:
        return yaml_has_comments(text)


class YamlLayout(DocumentLayout):
    """A file without anything in it is a list that has no records yet."""

    def holds_list(self, text: str) -> bool:
        data = self.loader.load(text)
        return _is_blank(data, self.at) or isinstance(holder_of(data, self.at), list)


def yaml_format(settings: Settings) -> Format:
    parser = YamlParser(settings.at, settings.strict)
    return Format(
        parser=parser,
        editor=YamlEditor(settings.at, parser),
        writer=YamlWriter(settings.at),
        lists=YamlList(settings.at),
        layout=YamlLayout(YamlLoader(settings.strict), settings.at),
        fields=YamlFieldAdder(settings.at),
        comments=YamlComments(),
        errors=(yaml.YAMLError,),
        schemas="yaml",
    )


# PyYAML comes without its C code on some systems. With it, reading a file is several times faster.
_FastLoader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)


def _is_blank(data: Any, at: str | None) -> bool:
    """Whether a YAML file has nothing, or only comments, where its records belong."""
    if at is not None and isinstance(data, dict) and at in data:
        data = data[at]
    return data is None


def load_yaml(text: str, strict: bool) -> tuple[Value, yaml.Node | None]:
    """The data, and the node it was made from, which knows the lines."""
    try:
        return _load(text, strict, _FastLoader)
    except yaml.YAMLError:
        # The errors of the loader in Python show the line that is wrong, and those in C don't
        return _load(text, strict, yaml.SafeLoader)


def _load(text: str, strict: bool, kind: type[yaml.SafeLoader]) -> tuple[Value, yaml.Node | None]:
    # These are the steps of yaml.load(), which would need a second pass to find the lines.
    loader = kind(text)
    try:
        root = loader.get_single_node()
        if root is None:
            return None, None
        if strict:
            _refuse_repeated_fields(root, set())
        return loader.construct_document(root), root
    finally:
        loader.dispose()


def _refuse_repeated_fields(node: yaml.Node, seen: MutableSet[yaml.Node]) -> None:
    """Refuse a field that is written twice, where PyYAML uses the last one."""
    if node in seen or not isinstance(node, yaml.CollectionNode):
        return
    seen.add(node)  # an alias is the same node again, and can even be inside of itself
    if isinstance(node, yaml.SequenceNode):
        for item in node.value:
            _refuse_repeated_fields(item, seen)
        return
    names = set()
    for key, value in node.value:
        _refuse_repeated_fields(value, seen)
        # A record may merge several others with "<<", and then replace their fields.
        if isinstance(key, yaml.ScalarNode) and key.tag != "tag:yaml.org,2002:merge":
            if (key.tag, key.value) in names:
                line = key.start_mark.line + 1
                raise ValueError(f"line {line}: {key.value!r} is written twice")
            names.add((key.tag, key.value))


def yaml_has_comments(text: str) -> bool:
    end = 0
    for token in yaml.scan(text, Loader=_FastLoader):
        if "#" in text[end : token.start_mark.index]:
            return True
        end = token.end_mark.index
    return "#" in text[end:]


def _yaml_records(text: str, at: str | None) -> tuple[yaml.Node | None, list[yaml.Node]]:
    """The node that holds the records, and a node for each."""
    return _record_nodes(yaml.compose(text, Loader=_FastLoader), at)


def _record_nodes(
    root: yaml.Node | None, at: str | None
) -> tuple[yaml.Node | None, list[yaml.Node]]:
    if at is not None and isinstance(root, yaml.MappingNode):
        # From the end, because fields that are merged in with "<<" are put before the own ones
        root = next(value for key, value in reversed(root.value) if key.value == at)
    if root is None:
        return None, []
    return root, root.value if isinstance(root, yaml.SequenceNode) else [root]


def add_to_yaml(text: str, at: str | None, additions: Additions) -> str:
    root, nodes = _yaml_records(text, at)
    if root is None:  # nothing but comments
        block = "".join(yaml_field(k, v, 0) for k, v in additions[0].items())
        return text + ("" if not text or text.endswith("\n") else "\n") + block
    # From the end, so that earlier positions stay right.
    original = text
    for node, new in reversed(list(zip(nodes, additions, strict=True))):
        if not new:
            continue
        if not isinstance(node, yaml.MappingNode):
            raise RewriteError("a record is not a mapping")
        start = node.start_mark.index
        if node.flow_style:
            if text[start] != "{":
                raise RewriteError("a record uses an anchor or tag")
            fields = {k: f"{k}: {json.dumps(plain(v), ensure_ascii=False)}" for k, v in new.items()}
            head = [f for k, f in fields.items() if goes_first(k, new)]
            tail = [f for k, f in fields.items() if not goes_first(k, new)]
            inside = text[start + 1 : node.end_mark.index - 1]
            parts = [*head, *([inside] if node.value else []), *tail]
            text = f"{text[: start + 1]}{', '.join(parts)}{text[node.end_mark.index - 1 :]}"
            continue
        first = node.value[0][0].start_mark
        keys = [k for k in new if goes_first(k, new)]
        front = "".join(yaml_field(k, new[k], first.column) for k in keys)
        rest = "".join(yaml_field(k, v, first.column) for k, v in new.items() if k not in keys)
        if rest:
            end = _line_end(original, _last_line(original, node))
            block = " " * first.column + rest.rstrip(" ")
            text = text[:end] + ("" if text[:end].endswith("\n") else "\n") + block + text[end:]
        text = text[: first.index] + front + text[first.index :]
    return text


class _Dumper(yaml.SafeDumper):
    """Writes texts of several lines as a block, and never uses anchors."""

    # PyYAML calls it with the value
    # ruff: ignore[unused-method-parameter]
    def ignore_aliases(self, data: Any) -> bool:
        return True


def _write_text(dumper: _Dumper, value: str) -> yaml.ScalarNode:
    # PyYAML writes a block of only empty lines in a way that it can't read
    style = None if "\n" not in value else "|" if value.strip() else '"'
    return dumper.represent_scalar("tag:yaml.org,2002:str", value, style=style)


_Dumper.add_representer(str, _write_text)


def yaml_field(name: str, value: Any, column: int, *, block: bool = False) -> str:
    """`name: value`, ending where the next field at this column can start.

    With `block`, a list has a line for each item, instead of only when it holds nested data.
    """
    if not isinstance(value, (date, datetime)):
        value = plain(value)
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
    return LINE_BREAK_BEFORE_TEXT.sub("\n" + indent, text) + indent


def _yaml_start(at: str | None) -> str:
    return "" if at is None else yaml_field(at, None, 0).split(":")[0] + ":\n"


def _yaml_item(record: Mapping[str, Any], column: int) -> str:
    """A record as an item of a list."""
    fields = "".join(yaml_field(k, v, column + 2) for k, v in record.items())
    return " " * column + "- " + (fields.rstrip(" ") or "{}\n")


def _append_yaml(text: str, at: str | None, records: Iterable[RawRecord]) -> str:
    root, nodes = _yaml_records(text, at)
    empty = root is None or root.tag == "tag:yaml.org,2002:null"
    if empty or (isinstance(root, yaml.SequenceNode) and not root.value):
        column = 0 if at is None else 2
        items = "".join(_yaml_item(r, column) for r in records)
        if root is None:
            return ended(text) + _yaml_start(at) + items
        before = text[: root.start_mark.index].rstrip(" ")
        after = text[root.end_mark.index :]
        return ended(before) + items + after.lstrip(" ").removeprefix("\n")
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
    return ended(text[:end]) + items + text[end:]


def edit_yaml(text: str, at: str | None, old: Any, new: Any) -> str:
    root, _ = _yaml_records(text, at)
    if isinstance(old, list) and not isinstance(root, yaml.SequenceNode):
        ((old,), (new,)) = (old, new)
    # From the end, so that earlier positions stay right.
    for start, end, replacement in sorted(_yaml_edits(text, root, old, new), reverse=True):
        text = text[:start] + replacement + text[end:]
    return text


def _yaml_edits(text: str, node: Any, old: Any, new: Any) -> Iterator[Edit]:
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
                if COMMENT_LINE.search(text[key.end_mark.index : end]):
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
        yield start, end, gap + yaml_scalar(new, node.style)
    else:
        raise RewriteError("can't change this value")


def _yaml_value_edits(
    text: str, node: yaml.MappingNode, key: Any, value: Any, old: Any, new: Any
) -> list[Edit]:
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
) -> Edit | None:
    """The edit that writes a field again, or None if that would lose something."""
    start, column = key.start_mark.index, key.start_mark.column
    collection = isinstance(value, yaml.CollectionNode)
    inline = node.flow_style or (collection and value.flow_style)
    end = value.end_mark.index if inline else _line_end(text, _last_line(text, value))
    own = " " * column + text[start:end]
    linked = (yaml.AnchorToken, yaml.AliasToken, yaml.TagToken)
    if any(isinstance(t, linked) for t in yaml.scan(own, Loader=_FastLoader)):
        return None
    # The scanner takes a comment behind the sign of a block of text as a part of it
    sign = isinstance(value, yaml.ScalarNode) and value.style in ("|", ">")
    if yaml_has_comments(own) or (sign and "#" in own.partition("\n")[0]):
        return None
    if inline:
        return value.start_mark.index, end, yaml_scalar(new, None)
    field = yaml_field(key.value, new, column, block=collection).rstrip(" ")
    if isinstance(new, list) and isinstance(value, yaml.SequenceNode):
        # Items may be further to the right than the name, or right below it
        shift = " " * (value.start_mark.column - column)
        field = LINE_BREAK_BEFORE_TEXT.sub("\n" + shift, field)
    return start, end, field


def _yaml_items_after(text: str, node: yaml.SequenceNode, items: Iterable[Any]) -> Edit:
    """The edit that adds items at the end of a list."""
    if node.flow_style:
        if text[node.start_mark.index] != "[":
            raise RewriteError("a list uses an anchor or tag")
        place = node.value[-1].end_mark.index if node.value else node.start_mark.index + 1
        added = ", ".join(yaml_scalar(item, None) for item in items)
        return place, place, f", {added}" if node.value else added
    place = _line_end(text, _last_line(text, node))
    indent = " " * node.start_mark.column
    lines = "".join(f"{indent}- {yaml_scalar(item, None)}\n" for item in items)
    return place, place, lines if text[:place].endswith("\n") else "\n" + lines


def yaml_scalar(value: Any, style: str | None) -> str:
    if isinstance(value, str) and style == '"':
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, str) and style == "'" and "\n" not in value:
        return "'" + value.replace("'", "''") + "'"
    if not isinstance(value, (date, datetime)):
        value = plain(value)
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
) -> Iterator[Edit]:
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
    ends = _line_ends(text)
    return ends[line] if line < len(ends) else len(text)


@lru_cache(maxsize=1)
def _line_ends(text: str) -> list[int]:
    # Kept for the next record, because counting from the top for each one is slow in a long file
    return [found.end() for found in LINE_BREAK.finditer(text)]


def _move_yaml(text: str, at: str | None, order: Collection[int]) -> str:
    if not text.endswith("\n"):
        text += "\n"  # the last record may end up elsewhere
    root, nodes = _yaml_records(text, at)
    assert isinstance(root, yaml.SequenceNode)  # a single record is not moved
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
    return move_blocks(lines, starts, _last_line(text, nodes[-1]) + 1, order, empty)


register(".yaml", yaml_format)
register(".yml", yaml_format)
