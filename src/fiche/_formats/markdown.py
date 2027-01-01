"""Markdown, where a file is one record: its front matter, and the text below."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

import yaml

from fiche._formats.base import Format, Settings, register
from fiche._formats.parts import CommentFinder, Editor, FieldAdder, Parser, Writer
from fiche._formats.records import Additions, Found, RawRecord
from fiche._formats.tools import ended
from fiche._formats.yaml import (
    add_to_yaml,
    edit_yaml,
    load_yaml,
    yaml_field,
    yaml_has_comments,
)

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping

FRONT_MATTER = re.compile(r"---[ \t]*\n((?:.*\n)*?)---[ \t]*(?:\n|$)")


@dataclass(frozen=True)
class MarkdownParser(Parser):
    at: str | None
    body: str | None
    strict: bool

    def parse(self, text: str) -> Iterator[Found]:
        if self.at is not None:
            raise ValueError("at= doesn't apply to Markdown files")
        start, end, content = _front_matter(text)
        # The empty lines make the line numbers in errors right.
        fields, _ = load_yaml("\n" * text.count("\n", 0, start) + text[start:end], self.strict)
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


@dataclass(frozen=True)
class MarkdownEditor(Editor):
    body: str | None
    parser: Parser

    def change(self, text: str, changed: Mapping[int, RawRecord]) -> str:
        start, end, content = _front_matter(text)
        below = text[end : len(text) - len(content)]  # the line that closes the fields
        (found,) = self.parser.parse(text)
        old, new = ({k: v for k, v in r.items() if k != self.body} for r in (found.raw, changed[0]))
        wanted = changed[0][self.body] if self.body else content
        if wanted not in (None, content):
            content, below = wanted, ended(below)
        return text[:start] + edit_yaml(text[start:end], None, old, new) + below + content


class MarkdownFieldAdder(FieldAdder):
    def add(self, text: str, additions: Additions) -> str:
        start, end, _ = _front_matter(text)
        front = add_to_yaml(text[start:end], None, additions)
        if start == 0:  # it had none
            front = f"---\n{front}---\n"
        return text[:start] + front + text[end:]


@dataclass(frozen=True)
class MarkdownWriter(Writer):
    body: str | None

    def write(self, record: RawRecord) -> str:
        front = "".join(yaml_field(k, v, 0) for k, v in record.items() if k != self.body)
        return f"---\n{front}---\n{record.get(self.body, '') if self.body else ''}"


class MarkdownComments(CommentFinder):
    """Only looks at the front matter, because the text below stays the same."""

    def has_comments(self, text: str) -> bool:
        start, end, _ = _front_matter(text)
        return yaml_has_comments(text[start:end])


def markdown_format(settings: Settings) -> Format:
    parser = MarkdownParser(settings.at, settings.body, settings.strict)
    return Format(
        parser=parser,
        editor=MarkdownEditor(settings.body, parser),
        writer=MarkdownWriter(settings.body),
        fields=MarkdownFieldAdder(),
        comments=MarkdownComments(),
        errors=(yaml.YAMLError,),
    )


def _front_matter(text: str) -> tuple[int, int, str]:
    """Where a Markdown file's fields start and end, and the content below them."""
    match = FRONT_MATTER.match(text)
    if match is None:
        return 0, 0, text
    return match.start(1), match.end(1), text[match.end() :]


register(".md", markdown_format)
register(".markdown", markdown_format)
