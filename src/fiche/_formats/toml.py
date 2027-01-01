"""TOML."""

from __future__ import annotations

import json
import re
import tomllib
from dataclasses import dataclass
from datetime import date, datetime, time
from functools import partial
from typing import TYPE_CHECKING, Any

from fiche._formats.base import Document, Format, Lists, Settings, register
from fiche._formats.records import Additions, Found, RawRecord, RewriteError
from fiche._formats.tools import ended, move_blocks, plain

if TYPE_CHECKING:
    from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence

TEXT = re.compile(r"\"{3}.*?\"{3}|'{3}.*?'{3}|\"(?:[^\"\\\n]|\\.)*\"|'[^'\n]*'", re.DOTALL)
COMMENT_OR_END = re.compile(r"[ \t]*#|$")
BARE_KEY = re.compile(r"[A-Za-z0-9_-]+")


@dataclass(frozen=True)
class Toml:
    at: str | None
    parse: Callable[[str], Iterator[Found]]

    def change(self, text: str, changed: Mapping[int, Any]) -> str:
        return _edit_toml(text, self.at, changed, [found.raw for found in self.parse(text)])

    def add_fields(self, text: str, additions: Additions) -> str:
        return _add_to_toml(text, self.at, additions)

    def arrange(self, text: str, order: Collection[int]) -> str:
        return _move_toml(text, self.at, order)

    def dump_one(self, record: RawRecord) -> str:
        return ("" if self.at is None else f"[{_toml_key(self.at)}]\n") + _toml_fields(record)

    def append(self, text: str, records: Iterable[RawRecord]) -> str:
        if self.at is None:
            raise RewriteError("a TOML list needs a name, so set at= on the collection")
        for record in records:
            gap = "\n" if text.strip() else ""
            text = f"{ended(text)}{gap}[[{_toml_key(self.at)}]]\n{_toml_fields(record)}"
        return text


def toml(settings: Settings) -> Format:
    document = Document(tomllib.loads, settings.at)
    file = Toml(settings.at, document.parse)
    return Format(
        parse=document.parse,
        change=file.change,
        dump_one=file.dump_one,
        lists=Lists(dump=partial(file.append, ""), append=file.append, arrange=file.arrange),
        holds_list=document.holds_list,
        other_entries=document.other_entries,
        add_fields=file.add_fields,
        has_comments=_toml_has_comments,
        blanks=(None,),
        schemas="toml",
    )


def _toml_has_comments(text: str) -> bool:
    return "#" in TEXT.sub("", text)


def _toml_starts(lines: Sequence[str], at: str, count: int) -> list[int]:
    header = re.compile(rf"""\s*\[\[\s*["']?{re.escape(at)}["']?\s*\]\]\s*(#.*)?$""")
    starts = [i for i, line in enumerate(lines) if header.match(line)]
    if len(starts) != count:
        raise RewriteError(f"can only rewrite TOML lists written as [[{at}]]")
    return starts


def _add_to_toml(text: str, at: str | None, additions: Additions) -> str:
    lines = text.split("\n")
    if at is None:
        first = (i for i, v in enumerate(lines) if v.strip() and not v.lstrip().startswith("#"))
        starts = [next(first, len(lines) - 1) - 1]
    elif isinstance(tomllib.loads(text)[at], dict):
        starts = [i for i, line in enumerate(lines) if line.strip() == f"[{at}]"]
        if len(starts) != 1:
            raise RewriteError(f"can't find [{at}]")
    else:
        starts = _toml_starts(lines, at, len(additions))
    for start, new in reversed(list(zip(starts, additions, strict=True))):
        lines[start + 1 : start + 1] = [
            f"{_toml_key(k)} = {_toml(v)}" for k, v in new.items() if v is not None
        ]
    return "\n".join(lines)


def _edit_toml(text: str, at: str | None, changed: Mapping[int, Any], old: Sequence[Any]) -> str:
    lines = text.split("\n")
    if at is None:
        starts = [-1]
    elif isinstance(tomllib.loads(text)[at], dict):
        starts = [i for i, line in enumerate(lines) if line.strip() == f"[{at}]"]
    else:
        starts = _toml_starts(lines, at, len(old))
    for i, record in sorted(changed.items(), reverse=True):
        before = old[i]
        for name in [n for n in before if n not in record or record[n] != before[n]]:
            field = re.compile(rf"""\s*(["']?){re.escape(name)}\1\s*=""")
            stop = starts[i + 1] if i + 1 < len(starts) else len(lines)
            found = [(n, m) for n in range(starts[i] + 1, stop) if (m := field.match(lines[n]))]
            if not found:
                raise RewriteError(f"can't find {name}, which may be in a table of its own")
            start, match = found[0]
            end, comment = _toml_value_end(lines, start, name)
            new = []
            if name in record:
                left = lines[start][: match.end()]
                new = [f"{left} {_toml(record[name])}{comment}"]
            lines[start:end] = new
            starts = [s + len(new) - (end - start) if s > start else s for s in starts]
    return "\n".join(lines)


def _toml_value_end(lines: Sequence[str], start: int, name: str) -> tuple[int, str]:
    """The line after a field, and the comment behind its value."""
    for end in range(start + 1, len(lines) + 1):
        field = "\n".join(lines[start:end])
        for sign in COMMENT_OR_END.finditer(field):
            comment = field[sign.start() :]
            if "\n" in comment:
                continue
            try:
                tomllib.loads(field[: sign.start()])
            except tomllib.TOMLDecodeError:
                continue
            if _toml_has_comments(field[: sign.start()]):
                raise RewriteError(f"{name} has a comment that would be lost")
            return end, comment
    raise RewriteError(f"can't find the end of {name}")


def _move_toml(text: str, at: str | None, order: Collection[int]) -> str:
    assert at is not None  # a file without it is a single record
    lines = text.split("\n")
    starts = _toml_starts(lines, at, len(tomllib.loads(text)[at]))
    end = len(lines)
    other = re.compile(rf"""\s*\[(?!\[?\s*["']?{re.escape(at)}["']?\s*[\].])[^\]]*\]""")
    for i in range(starts[-1] + 1, len(lines)):
        if other.match(lines[i]) and not lines[i].rstrip().endswith(","):
            end = i
            break
    while end > starts[-1] and not lines[end - 1].strip():
        end -= 1
    return move_blocks(lines, starts, end, order, "" if order else f"{_toml_key(at)} = []")


def _toml_key(name: str) -> str:
    return name if BARE_KEY.fullmatch(name) else json.dumps(name)


def _toml_fields(record: Mapping[str, Any]) -> str:
    # TOML has no empty value, so those fields are left out.
    return "".join(f"{_toml_key(k)} = {_toml(v)}\n" for k, v in record.items() if v is not None)


def _toml(value: Any) -> str:
    if isinstance(value, (date, datetime, time)):
        return value.isoformat()
    value = plain(value)
    if isinstance(value, list):
        return "[" + ", ".join(map(_toml, value)) + "]"
    if isinstance(value, dict):
        return "{" + ", ".join(f"{_toml_key(k)} = {_toml(v)}" for k, v in value.items()) + "}"
    if value is None:
        raise RewriteError("TOML can't hold an empty value inside a list or table")
    return json.dumps(value, ensure_ascii=False)


register(".toml", toml)
