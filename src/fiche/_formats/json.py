"""JSON, JSON with comments, and JSON Lines."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from itertools import starmap
from typing import TYPE_CHECKING, Any

from fiche._formats.base import Format, Settings, register
from fiche._formats.documents import DocumentLayout, DocumentParser, Loader
from fiche._formats.lines import Line, LineEditor, LineParser, lines
from fiche._formats.parts import CommentFinder, Editor, FieldAdder, ListEditor, Parser, Writer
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
class JsonLoader(Loader):
    """Unless `strict`, a field that is written twice has its last value."""

    strict: bool

    def load(self, text: str) -> Value:
        return json.loads(text, object_pairs_hook=_fields if self.strict else None)


@dataclass(frozen=True)
class JsoncLoader(Loader):
    """Reads what another loader would without the comments and trailing commas."""

    json: Loader

    def load(self, text: str) -> Value:
        return self.json.load(_without_comments(text))


@dataclass(frozen=True)
class LosslessLoader(Loader):
    """Reads a file that is about to be written again, which would lose its comments."""

    json: Loader

    def load(self, text: str) -> Value:
        if _without_comments(text) != text:
            raise RewriteError("JSON with comments or trailing commas can only be read for now")
        return self.json.load(text)


@dataclass(frozen=True)
class JsonFile:
    """Writes a file again in the style that it has."""

    loader: Loader
    at: str | None

    def edit(self, text: str, edit: Callable[[Sequence[Any]], Sequence[Any]]) -> str:
        """Change the list of records, or a list with only the single one."""
        data = self.loader.load(text)
        holder = holder_of(data, self.at)
        records = edit(holder) if isinstance(holder, list) else edit([holder])[0]
        new = plain(records)
        if self.at is not None and isinstance(data, dict):
            new = {**data, self.at: new}
        return _style_of(text)(new)

    def write(self, records: Value) -> str:
        return _new_json(records if self.at is None else {self.at: records})

    def append(self, text: str, records: Iterable[RawRecord]) -> str:
        data = self.loader.load(text)
        items = holder_of(data, self.at)
        if not isinstance(items, list):
            raise RewriteError("this file holds a single record, not a list")
        # An empty list doesn't show how to write one with records.
        write = _style_of(text) if items else _new_json
        items += [plain(r) for r in records]
        return write(data)


@dataclass(frozen=True)
class JsonEditor(Editor):
    file: JsonFile

    def change(self, text: str, changed: Mapping[int, RawRecord]) -> str:
        return self.file.edit(text, lambda items: list(starmap(changed.get, enumerate(items))))


@dataclass(frozen=True)
class JsonWriter(Writer):
    file: JsonFile

    def write(self, record: RawRecord) -> str:
        return self.file.write(plain(record))


@dataclass(frozen=True)
class JsonList(ListEditor):
    file: JsonFile

    def write(self, records: Iterable[RawRecord]) -> str:
        return self.file.write([plain(record) for record in records])

    def append(self, text: str, records: Iterable[RawRecord]) -> str:
        return self.file.append(text, records)

    def arrange(self, text: str, order: Iterable[int]) -> str:
        return self.file.edit(text, lambda items: [items[i] for i in order])


@dataclass(frozen=True)
class JsonFieldAdder(FieldAdder):
    file: JsonFile

    def add(self, text: str, additions: Iterable[RawRecord]) -> str:
        return self.file.edit(
            text,
            lambda items: [
                _merged(item, new) if new else item
                for item, new in zip(items, additions, strict=True)
            ],
        )


class JsoncComments(CommentFinder):
    def has_comments(self, text: str) -> bool:
        return COMMENT_SIGN.search(TEXT.sub("", text)) is not None


@dataclass(frozen=True)
class JsonLine(Line):
    loader: Loader

    def read(self, line: str) -> Value:
        return self.loader.load(line)

    def write(self, record: RawRecord) -> str:
        return json.dumps(plain(record), ensure_ascii=False)


@dataclass(frozen=True)
class JsonLineFieldAdder(FieldAdder):
    parser: Parser
    editor: Editor

    def add(self, text: str, additions: Iterable[RawRecord]) -> str:
        records = enumerate(zip(self.parser.parse(text), additions, strict=True))
        changed = {i: _merged(old.raw, new) for i, (old, new) in records if new}
        return self.editor.change(text, changed)


def json_format(settings: Settings) -> Format:
    file = JsonFile(JsonLoader(strict=False), settings.at)
    return _document(settings, JsonLoader(settings.strict), file)


def jsonc_format(settings: Settings) -> Format:
    file = JsonFile(LosslessLoader(JsonLoader(strict=False)), settings.at)
    loader = JsoncLoader(JsonLoader(settings.strict))
    return _document(settings, loader, file, JsoncComments())


def _document(
    settings: Settings, loader: Loader, file: JsonFile, comments: CommentFinder | None = None
) -> Format:
    return Format(
        parser=DocumentParser(loader, settings.at),
        editor=JsonEditor(file),
        writer=JsonWriter(file),
        lists=JsonList(file),
        layout=DocumentLayout(loader, settings.at),
        fields=JsonFieldAdder(file),
        comments=comments,
        schemas="json",
    )


def jsonl_format(settings: Settings) -> Format:
    line = JsonLine(JsonLoader(settings.strict))
    return lines(line, fields=JsonLineFieldAdder(LineParser(line), LineEditor(line)))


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


def _style_of(text: str) -> Callable[[Value], str]:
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
