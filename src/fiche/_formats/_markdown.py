"""Markdown, where a file is one record: its front matter, and the text below."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

import yaml

from fiche._formats._base import Additions, Format, Found, Record, RewriteError
from fiche._formats._yaml import (
    _add_to_yaml,
    _edit_yaml,
    _load_yaml,
    _yaml_field,
    _yaml_has_comments,
)

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence


class Markdown(Format):
    suffixes = (".md", ".markdown")
    errors = (yaml.YAMLError,)
    single = True

    def parse(
        self, text: str, at: str | None, body: str | None, *, strict: bool
    ) -> Iterator[Found]:
        if at is not None:
            raise ValueError("at= doesn't apply to Markdown files")
        start, end, content = _front_matter(text)
        # The empty lines make the line numbers in errors right.
        fields, _ = _load_yaml("\n" * text.count("\n", 0, start) + text[start:end], strict)
        if fields is None:
            fields = {}
        if not isinstance(fields, dict):
            # Every problem with a file is a ValueError
            # ruff: ignore[type-check-without-type-error]
            raise ValueError(f"expected fields in the front matter, found {type(fields).__name__}")
        if body is not None:
            if body in fields:
                raise ValueError(f"{body!r} is in the front matter, but holds the text below it")
            fields[body] = content
        yield Found("front matter", None, fields)

    def rewrite(self, text: str, at: str | None, additions: Additions, order: Sequence[int]) -> str:
        start, end, _ = _front_matter(text)
        front = _add_to_yaml(text[start:end], None, additions)
        if start == 0 and front:  # it had none
            front = f"---\n{front}---\n"
        return text[:start] + front + text[end:]

    def edit(
        self,
        text: str,
        at: str | None,
        body: str | None,
        old: Sequence[Any],
        new: Sequence[Any | None],
    ) -> str:
        start, end, _ = _front_matter(text)
        fields = [{k: v for k, v in r[0].items() if k != body} for r in (old, new) if r[0]]
        return text[:start] + _edit_yaml(text[start:end], None, *fields) + text[end:]

    def dump(
        self, records: Sequence[Record], at: str | None, body: str | None, *, many: bool
    ) -> str:
        if many:
            raise RewriteError("a Markdown file holds a single record")
        (record,) = records
        front = "".join(_yaml_field(k, v, 0) for k, v in record.items() if k != body)
        return f"---\n{front}---\n{record.get(body, '') if body else ''}"

    def append(self, text: str, at: str | None, records: Sequence[Record]) -> str:
        raise RewriteError("this file holds a single record, not a list")

    def holds_list(self, text: str, at: str | None) -> bool:
        return False

    def has_comments(self, text: str) -> bool:
        start, end, _ = _front_matter(text)
        return _yaml_has_comments(text[start:end])


def _front_matter(text: str) -> tuple[int, int, str]:
    """Where a Markdown file's fields start and end, and the content below them."""
    match = re.match(r"---[ \t]*\n((?:.*\n)*?)---[ \t]*(?:\n|$)", text)
    if match is None:
        return 0, 0, text
    return match.start(1), match.end(1), text[match.end() :]
