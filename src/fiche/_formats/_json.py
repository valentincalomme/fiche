"""JSON, JSON with comments, and JSON Lines."""

from __future__ import annotations

import json
import re
from itertools import starmap
from typing import TYPE_CHECKING, Any

from fiche._formats._base import (
    Additions,
    CommentFormat,
    Document,
    FieldFormat,
    Lines,
    Record,
    RewriteError,
    _goes_first,
    _plain,
    _refuse_repeated,
    holder_of,
    register,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence


class JsonFormat(FieldFormat):
    """What files with one JSON value and files with many have in common."""

    def read(self, text: str) -> Any:
        """A JSON value. Unless `strict`, a field that is written twice has its last value."""
        return json.loads(text, object_pairs_hook=_fields if self.strict else None)


@register(".json")
class Json(JsonFormat, Document):
    schemas = "json"

    def load(self, text: str) -> Any:
        return self.read(text)

    def editable(self, text: str) -> Any:
        """The value of a file that is about to be written again."""
        return json.loads(text)

    def change(self, text: str, changed: Mapping[int, Any]) -> str:
        return self._edit(text, lambda items: list(starmap(changed.get, enumerate(items))))

    def add_fields(self, text: str, additions: Additions) -> str:
        return self._edit(
            text,
            lambda items: [
                _merged(item, new) if new else item
                for item, new in zip(items, additions, strict=True)
            ],
        )

    def arrange(self, text: str, order: Sequence[int]) -> str:
        return self._edit(text, lambda items: [items[i] for i in order])

    def _edit(self, text: str, edit: Callable[[Sequence[Any]], Sequence[Any]]) -> str:
        """Change the list of records, or a list with only the single one."""
        data = self.editable(text)
        holder = holder_of(data, self.at)
        records = edit(holder) if isinstance(holder, list) else edit([holder])[0]
        new = _plain(records)
        return str(_json_style(text)(new if self.at is None else {**data, self.at: new}))

    def dump_one(self, record: Record) -> str:
        return self._dump(_plain(record))

    def dump_list(self, records: Sequence[Record]) -> str:
        return self._dump([_plain(record) for record in records])

    def _dump(self, data: Any) -> str:
        return _new_json(data if self.at is None else {self.at: data})

    def append(self, text: str, records: Sequence[Record]) -> str:
        data = self.editable(text)
        items = holder_of(data, self.at)
        if not isinstance(items, list):
            raise RewriteError("this file holds a single record, not a list")
        items += [_plain(r) for r in records]
        # An empty list doesn't show how to write one with records.
        return str((_json_style(text) if len(items) > len(records) else _new_json)(data))


@register(".jsonc")
class Jsonc(Json, CommentFormat):
    def load(self, text: str) -> Any:
        return super().load(_without_comments(text))

    def editable(self, text: str) -> Any:
        if _without_comments(text) != text:
            raise RewriteError("JSON with comments or trailing commas can only be read for now")
        return super().editable(text)

    def has_comments(self, text: str) -> bool:
        string = r'"(?:[^"\\]|\\.)*"'
        return re.search(r"//|/\*", re.sub(string, "", text)) is not None


@register(".jsonl")
class Jsonl(JsonFormat, Lines):
    def read_line(self, line: str) -> Any:
        return self.read(line)

    def write_line(self, record: Record) -> str:
        return json.dumps(_plain(record), ensure_ascii=False) + "\n"

    def add_fields(self, text: str, additions: Additions) -> str:
        records = enumerate(zip(self.parse(text), additions, strict=True))
        return self.change(text, {i: _merged(old.raw, new) for i, (old, new) in records if new})


def _fields(pairs: Sequence[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(pairs)
    if len(result) < len(pairs):
        _refuse_repeated([name for name, _ in pairs])
    return result


def _merged(record: Mapping[str, Any], new: Mapping[str, Any]) -> dict[str, Any]:
    first = {k: _plain(v) for k, v in new.items() if _goes_first(k, new)}
    return {**first, **{k: v for k, v in record.items() if k not in first}, **_plain(new)}


def _new_json(value: Any) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


def _json_style(text: str) -> Any:
    """A function that writes JSON the way this text is written, as far as can be told."""
    end = "\n" if text.endswith("\n") else ""
    indent = re.search(r"^[\[{]\n([ \t]+)", text)
    ascii_only = "\\u" in text and text.isascii()

    def dump(value: Any) -> str:
        width = indent.group(1) if indent else None
        return json.dumps(value, indent=width, ensure_ascii=ascii_only) + end

    return dump


def _without_comments(text: str) -> str:
    """Blank out comments and trailing commas, so that error positions stay right."""
    string = r'"(?:[^"\\]|\\.)*"'

    def blank(match: re.Match[str]) -> str:
        found = match.group()
        return found if found.startswith('"') else re.sub(r"[^\n]", " ", found)

    text = re.sub(rf"{string}|//[^\n]*|/\*.*?\*/", blank, text, flags=re.DOTALL)
    return re.sub(rf"{string}|,(?=\s*[\]}}])", blank, text)
