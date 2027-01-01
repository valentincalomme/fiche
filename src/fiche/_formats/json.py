"""JSON, JSON with comments, and JSON Lines."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, replace
from functools import partial
from itertools import starmap
from typing import TYPE_CHECKING, Any

from fiche._formats.base import Document, Format, Lists, Settings, lines, register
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


@dataclass(frozen=True)
class Json:
    """Writes a file with one JSON value again, in the same style."""

    at: str | None
    editable: Callable[[str], Value]
    """The value of a file that is about to be written again."""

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


def json_format(settings: Settings) -> Format:
    return _whole_file(settings, _reader(settings), json.loads)


def jsonc_format(settings: Settings) -> Format:
    read = _reader(settings)

    def load(text: str) -> Value:
        return read(_without_comments(text))

    return replace(_whole_file(settings, load, _without_loss), has_comments=_has_comments)


def jsonl_format(settings: Settings) -> Format:
    each = lines(_reader(settings), _write_line)

    def add_fields(text: str, additions: Iterable[RawRecord]) -> str:
        records = enumerate(zip(each.parse(text), additions, strict=True))
        return each.change(text, {i: _merged(old.raw, new) for i, (old, new) in records if new})

    return replace(each, add_fields=add_fields)


def _whole_file(
    settings: Settings, load: Callable[[str], Value], editable: Callable[[str], Value]
) -> Format:
    document = Document(load, settings.at)
    file = Json(settings.at, editable)
    return Format(
        parse=document.parse,
        change=file.change,
        dump_one=file.dump_one,
        lists=Lists(dump=file.dump_list, append=file.append, arrange=file.arrange),
        holds_list=document.holds_list,
        other_entries=document.other_entries,
        add_fields=file.add_fields,
        schemas="json",
    )


def _reader(settings: Settings) -> Callable[[str], Value]:
    """Reads a JSON value. Unless `strict`, a field that is written twice has its last value."""
    return partial(json.loads, object_pairs_hook=_fields if settings.strict else None)


def _write_line(record: RawRecord) -> str:
    return json.dumps(plain(record), ensure_ascii=False)


def _without_loss(text: str) -> Value:
    if _without_comments(text) != text:
        raise RewriteError("JSON with comments or trailing commas can only be read for now")
    return json.loads(text)


def _has_comments(text: str) -> bool:
    return COMMENT_SIGN.search(TEXT.sub("", text)) is not None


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


register(".json", json_format)
register(".jsonc", jsonc_format)
register(".jsonl", jsonl_format)
