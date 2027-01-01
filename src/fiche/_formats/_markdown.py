"""Markdown, where a file is one record: its front matter, and the text below."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

import yaml

from fiche._formats._base import (
    Additions,
    CommentFormat,
    FieldFormat,
    Found,
    Record,
    _ended,
    register,
)
from fiche._formats._yaml import (
    _add_to_yaml,
    _edit_yaml,
    _load_yaml,
    _yaml_field,
    _yaml_has_comments,
)

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping


@register(".md", ".markdown")
class Markdown(FieldFormat, CommentFormat):
    errors = (yaml.YAMLError,)

    def parse(self, text: str) -> Iterator[Found]:
        if self.at is not None:
            raise ValueError("at= doesn't apply to Markdown files")
        start, end, content = _front_matter(text)
        # The empty lines make the line numbers in errors right.
        fields, _ = _load_yaml("\n" * text.count("\n", 0, start) + text[start:end], self.strict)
        if fields is None:
            fields = {}
        if not isinstance(fields, dict):
            # Every problem with a file is a ValueError
            # ruff: ignore[type-check-without-type-error]
            raise ValueError(f"expected fields in the front matter, found {type(fields).__name__}")
        if self.body is not None:
            if self.body in fields:
                raise ValueError(
                    f"{self.body!r} is in the front matter, but holds the text below it"
                )
            fields[self.body] = content
        yield Found("front matter", None, fields)

    def change(self, text: str, changed: Mapping[int, Any]) -> str:
        start, end, content = _front_matter(text)
        below = text[end : len(text) - len(content)]  # the line that closes the fields
        (found,) = self.parse(text)
        old, new = ({k: v for k, v in r.items() if k != self.body} for r in (found.raw, changed[0]))
        wanted = changed[0][self.body] if self.body else content
        if wanted not in (None, content):
            content, below = wanted, _ended(below)
        return text[:start] + _edit_yaml(text[start:end], None, old, new) + below + content

    def add_fields(self, text: str, additions: Additions) -> str:
        start, end, _ = _front_matter(text)
        front = _add_to_yaml(text[start:end], None, additions)
        if start == 0:  # it had none
            front = f"---\n{front}---\n"
        return text[:start] + front + text[end:]

    def dump_one(self, record: Record) -> str:
        front = "".join(_yaml_field(k, v, 0) for k, v in record.items() if k != self.body)
        return f"---\n{front}---\n{record.get(self.body, '') if self.body else ''}"

    def has_comments(self, text: str) -> bool:
        start, end, _ = _front_matter(text)
        return _yaml_has_comments(text[start:end])


def _front_matter(text: str) -> tuple[int, int, str]:
    """Where a Markdown file's fields start and end, and the content below them."""
    match = re.match(r"---[ \t]*\n((?:.*\n)*?)---[ \t]*(?:\n|$)", text)
    if match is None:
        return 0, 0, text
    return match.start(1), match.end(1), text[match.end() :]
