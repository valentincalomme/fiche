"""The parts of formats whose files are one value, such as JSON."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING

from fiche._formats.parts import Layout, Parser
from fiche._formats.tools import holder_of, records_in

if TYPE_CHECKING:
    from collections.abc import Iterator

    from fiche._formats.records import Found, Value


class Loader(ABC):
    """Reads a whole file at once. This is what differs between the formats."""

    @abstractmethod
    def load(self, text: str) -> Value:
        """The value of the file."""


@dataclass(frozen=True)
class DocumentParser(Parser):
    """Finds the records at the top of the value, or in the entry `at`."""

    loader: Loader
    at: str | None

    def parse(self, text: str) -> Iterator[Found]:
        return records_in(holder_of(self.loader.load(text), self.at))


@dataclass(frozen=True)
class DocumentLayout(Layout):
    loader: Loader
    at: str | None

    def holds_list(self, text: str) -> bool:
        return isinstance(holder_of(self.loader.load(text), self.at), list)

    def other_entries(self, text: str) -> list[str]:
        data = None if self.at is None else self.loader.load(text)
        return [str(name) for name in data if name != self.at] if isinstance(data, dict) else []
