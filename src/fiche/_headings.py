"""A rule for the headings of a Markdown text."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

from pydantic_core import CoreSchema, PydanticCustomError, core_schema

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator

    from pydantic import GetCoreSchemaHandler


class Headings:
    """Requires a text to have exactly these headings, in this order.

    Use it as Annotated[str, Headings("# *", "## Goal", "*", "## Result")]. "## *" stands
    for one heading of that level with any text, and "*" for any number of other headings.
    """

    def __init__(self, *expected: str) -> None:
        for item in expected:
            if item != "*" and not re.fullmatch(r"#{1,6} \S(.*\S)?", item):
                raise ValueError(f"{item!r} is not '*' or a heading such as '## Goal'")
        self.expected = expected

    # Pydantic looks for this name
    # ruff: ignore[bad-dunder-method-name]
    def __get_pydantic_core_schema__(
        self, source: Any, handler: GetCoreSchemaHandler
    ) -> CoreSchema:
        return core_schema.no_info_after_validator_function(self._validate, handler(source))

    def _validate(self, text: Any) -> Any:
        if text is not None:
            problem = self.problem(text)
            if problem:
                # Pydantic fills in the second text with the third
                # ruff: ignore[possibly-missing-f-string-prefix]
                raise PydanticCustomError("headings", "{problem}", {"problem": problem})
        return text

    def problem(self, text: str) -> str | None:
        """What is wrong with the text's headings, or None."""
        # Every position in `expected` that the headings so far can have led to.
        states = self._skip({0})
        for heading in find_headings(text):
            following = {
                s if self.expected[s] == "*" else s + 1
                for s in states
                if s < len(self.expected) and self._fits(self.expected[s], heading)
            }
            if not following:
                return f"found {heading!r} where {self._wanted(states)} should be"
            states = self._skip(following)
        if len(self.expected) not in states:
            return f"{self._wanted(states)} is missing"
        return None

    def _skip(self, states: Iterable[int]) -> set[int]:
        """Add the positions reached by letting a "*" stand for nothing."""
        result = set(states)
        for s in range(len(self.expected)):
            if s in result and self.expected[s] == "*":
                result.add(s + 1)
        return result

    def _fits(self, item: str, heading: str) -> bool:
        if item == "*":
            return True
        if item.endswith("# *"):
            return heading.split(" ", maxsplit=1)[0] == item.split(" ", maxsplit=1)[0]
        return heading == item

    def _wanted(self, states: Iterable[int]) -> str:
        names = [
            "the end" if s == len(self.expected) else repr(self.expected[s])
            for s in sorted(states)
            if s == len(self.expected) or self.expected[s] != "*"
        ]
        return " or ".join(names)


def find_headings(text: str) -> Iterator[str]:
    """Each heading as "## Text", leaving out what looks like one in code or comments."""
    fence = ""
    comment = False
    previous = ""  # the line above, if it can be the text of an underlined heading
    for line in text.splitlines():
        if comment:
            comment = "-->" not in line
            continue
        if fence:
            if re.fullmatch(rf" {{0,3}}{re.escape(fence[0])}{{{len(fence)},}}\s*", line):
                fence = ""
            continue
        opening = re.match(r" {0,3}(`{3,}(?=[^`]*$)|~{3,})", line)
        if opening:
            fence, previous = opening.group(1), ""
            continue
        if re.match(r" {0,3}<!--", line):
            comment, previous = "-->" not in line, ""
            continue
        marked = re.match(r" {0,3}(#{1,6})(?:[ \t]+(.*?))??(?:[ \t]+#+)?[ \t]*$", line)
        underline = re.fullmatch(r" {0,3}(=+|-+)[ \t]*", line)
        if marked:
            yield f"{marked.group(1)} {marked.group(2) or ''}".rstrip()
            previous = ""
        elif underline and previous:
            yield f"{'#' if '=' in line else '##'} {previous}"
            previous = ""
        else:
            plain = re.match(r" {0,3}(?![>\s]|[-*+][ \t]|\d+[.)][ \t]|\|)\S", line)
            previous = line.strip() if plain else ""
