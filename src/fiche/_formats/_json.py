"""JSON, JSON with comments, and JSON Lines."""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING, Any

from fiche._formats._base import (
    Additions,
    Document,
    Found,
    Record,
    RewriteError,
    Rows,
    _ended,
    _goes_first,
    _plain,
    _refuse_repeated,
    holder_of,
)

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping, Sequence


class Json(Document):
    suffixes = (".json",)
    schemas = "json"

    def load(self, text: str, *, strict: bool = True) -> Any:
        return _load_json(text, strict)

    def editable(self, text: str) -> Any:
        """The value of a file that is about to be written again."""
        return json.loads(text)

    def rewrite(self, text: str, at: str | None, additions: Additions, order: Sequence[int]) -> str:
        return _rewrite_json(text, self.editable(text), at, additions, order)

    def edit(
        self,
        text: str,
        at: str | None,
        body: str | None,
        old: Sequence[Any],
        new: Sequence[Any | None],
    ) -> str:
        data = self.editable(text)
        many = isinstance(holder_of(data, at), list)
        records = _plain([record for record in new if record is not None] if many else new[0])
        return str(_json_style(text)(records if at is None else {**data, at: records}))

    def dump(
        self, records: Sequence[Record], at: str | None, body: str | None, *, many: bool
    ) -> str:
        plain = [_plain(record) for record in records]
        data = plain if many else plain[0]
        return _new_json(data if at is None else {at: data})

    def append(self, text: str, at: str | None, records: Sequence[Record]) -> str:
        data = self.editable(text)
        items = holder_of(data, at)
        if not isinstance(items, list):
            raise RewriteError("this file holds a single record, not a list")
        items += [_plain(r) for r in records]
        # An empty list doesn't show how to write one with records.
        return str((_json_style(text) if len(items) > len(records) else _new_json)(data))


class Jsonc(Json):
    suffixes = (".jsonc",)

    def load(self, text: str, *, strict: bool = True) -> Any:
        return super().load(_without_comments(text), strict=strict)

    def editable(self, text: str) -> Any:
        if _without_comments(text) != text:
            raise RewriteError("JSON with comments or trailing commas can only be read for now")
        return super().editable(text)

    def has_comments(self, text: str) -> bool:
        string = r'"(?:[^"\\]|\\.)*"'
        return re.search(r"//|/\*", re.sub(string, "", text)) is not None


class Jsonl(Rows):
    suffixes = (".jsonl",)

    def parse(
        self, text: str, at: str | None, body: str | None, *, strict: bool
    ) -> Iterator[Found]:
        for number, line in enumerate(text.split("\n"), start=1):
            if line.strip():
                try:
                    yield Found(f"line {number}", number, _load_json(line, strict))
                except ValueError as error:
                    raise ValueError(f"line {number}: {error}") from error

    def rewrite(self, text: str, at: str | None, additions: Additions, order: Sequence[int]) -> str:
        lines = [line for line in text.split("\n") if line.strip()]
        lines = [
            _json_line(_merged(json.loads(line), new)) if new else line + "\n"
            for line, new in zip(lines, additions, strict=True)
        ]
        return "".join(lines[i] for i in order)

    def edit(
        self,
        text: str,
        at: str | None,
        body: str | None,
        old: Sequence[Any],
        new: Sequence[Any | None],
    ) -> str:
        lines = [line for line in text.split("\n") if line.strip()]
        return "".join(
            line + "\n" if record == before else _json_line(record)
            for line, before, record in zip(lines, old, new, strict=True)
            if record is not None
        )

    def append(self, text: str, at: str | None, records: Sequence[Record]) -> str:
        return _ended(text) + "".join(map(_json_line, records))


def _json_line(record: Any) -> str:
    return json.dumps(_plain(record), ensure_ascii=False) + "\n"


def _load_json(text: str, strict: bool) -> Any:
    def fields(pairs: Sequence[tuple[str, Any]]) -> dict[str, Any]:
        result = dict(pairs)
        if len(result) < len(pairs):
            _refuse_repeated([name for name, _ in pairs])
        return result

    return json.loads(text, object_pairs_hook=fields if strict else None)


def _rewrite_json(
    text: str, data: Any, at: str | None, additions: Additions, order: Sequence[int]
) -> str:
    dump = _json_style(text)
    records = data if at is None else data[at]
    many = isinstance(records, list)
    items = [
        _merged(item, new) if new else item
        for item, new in zip(records if many else [records], additions, strict=True)
    ]
    changed = [items[i] for i in order] if many else items[0]
    if at is None:
        data = changed
    else:
        data[at] = changed
    return str(dump(data))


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
