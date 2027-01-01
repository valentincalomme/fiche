"""JSON, JSON with comments, and JSON Lines."""

from __future__ import annotations

import json
import re
from itertools import starmap
from typing import TYPE_CHECKING, Any

from fiche._formats.base import CommentFormat, Document, FieldFormat, Lines, register
from fiche._formats.records import RawRecord, RewriteError, Value
from fiche._formats.tools import goes_first, holder_of, plain, refuse_repeated

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping, Sequence

STRING = r'"(?:[^"\\]|\\.)*"'
TEXT = re.compile(STRING)
COMMENT_SIGN = re.compile(r"//|/\*")
# Strings too, so that what looks like a comment inside one is left alone
COMMENT = re.compile(rf"{STRING}|//[^\n]*|/\*.*?\*/", re.DOTALL)
TRAILING_COMMA = re.compile(rf"{STRING}|,(?=\s*[\]}}])")
NOT_LINE_BREAK = re.compile(r"[^\n]")
INDENT = re.compile(r"[\[{]\n([ \t]+)")


class JsonFormat(FieldFormat):
    """What files with one JSON value and files with many have in common."""

    def read(self, text: str) -> Value:
        """A JSON value. Unless `strict`, a field that is written twice has its last value."""
        return json.loads(text, object_pairs_hook=_fields if self.strict else None)


@register(".json")
class Json(JsonFormat, Document):
    schemas = "json"

    def load(self, text: str) -> Value:
        return self.read(text)

    def editable(self, text: str) -> Value:
        """The value of a file that is about to be written again."""
        return json.loads(text)

    def change(self, text: str, changed: Mapping[int, Any]) -> str:
        return self._edit(text, lambda items: list(starmap(changed.get, enumerate(items))))

    def add_fields(self, text: str, additions: Iterable[RawRecord]) -> str:
        return self._edit(
            text,
            lambda items: [
                _merged(item, new) if new else item
                for item, new in zip(items, additions, strict=True)
            ],
        )

    def arrange(self, text: str, order: Iterable[int]) -> str:
        return self._edit(text, lambda items: [items[i] for i in order])

    def _edit(self, text: str, edit: Callable[[Sequence[Any]], Sequence[Any]]) -> str:
        """Change the list of records, or a list with only the single one."""
        data = self.editable(text)
        holder = holder_of(data, self.at)
        records = edit(holder) if isinstance(holder, list) else edit([holder])[0]
        new = plain(records)
        if self.at is not None and isinstance(data, dict):
            new = {**data, self.at: new}
        return _json_style(text)(new)

    def dump_one(self, record: RawRecord) -> str:
        return self._dump(plain(record))

    def dump_list(self, records: Iterable[RawRecord]) -> str:
        return self._dump([plain(record) for record in records])

    def _dump(self, data: Value) -> str:
        return _new_json(data if self.at is None else {self.at: data})

    def append(self, text: str, records: Iterable[RawRecord]) -> str:
        data = self.editable(text)
        items = holder_of(data, self.at)
        if not isinstance(items, list):
            raise RewriteError("this file holds a single record, not a list")
        # An empty list doesn't show how to write one with records.
        write = _json_style(text) if items else _new_json
        items += [plain(r) for r in records]
        return write(data)


@register(".jsonc")
class Jsonc(Json, CommentFormat):
    def load(self, text: str) -> Value:
        return super().load(_without_comments(text))

    def editable(self, text: str) -> Value:
        if _without_comments(text) != text:
            raise RewriteError("JSON with comments or trailing commas can only be read for now")
        return super().editable(text)

    def has_comments(self, text: str) -> bool:
        return COMMENT_SIGN.search(TEXT.sub("", text)) is not None


@register(".jsonl")
class Jsonl(JsonFormat, Lines):
    def read_line(self, line: str) -> Value:
        return self.read(line)

    def write_line(self, record: RawRecord) -> str:
        return json.dumps(plain(record), ensure_ascii=False) + "\n"

    def add_fields(self, text: str, additions: Iterable[RawRecord]) -> str:
        records = enumerate(zip(self.parse(text), additions, strict=True))
        return self.change(text, {i: _merged(old.raw, new) for i, (old, new) in records if new})


def _fields(pairs: Sequence[tuple[str, Value]]) -> dict[str, Value]:
    result = dict(pairs)
    if len(result) < len(pairs):
        refuse_repeated([name for name, _ in pairs])
    return result


def _merged(record: RawRecord, new: RawRecord) -> dict[str, Value]:
    first = {k: plain(v) for k, v in new.items() if goes_first(k, new)}
    return {
        **first,
        **{k: v for k, v in record.items() if k not in first},
        **{k: plain(v) for k, v in new.items()},
    }


def _new_json(value: Value) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


def _json_style(text: str) -> Callable[[Value], str]:
    """A function that writes JSON the way this text is written, as far as can be told."""
    end = "\n" if text.endswith("\n") else ""
    indent = INDENT.match(text)
    ascii_only = "\\u" in text and text.isascii()

    def dump(value: Value) -> str:
        width = indent.group(1) if indent else None
        return json.dumps(value, indent=width, ensure_ascii=ascii_only) + end

    return dump


def _without_comments(text: str) -> str:
    """Blank out comments and trailing commas, so that error positions stay right."""

    def blank(match: re.Match[str]) -> str:
        found = match.group()
        return found if found.startswith('"') else NOT_LINE_BREAK.sub(" ", found)

    return TRAILING_COMMA.sub(blank, COMMENT.sub(blank, text))
