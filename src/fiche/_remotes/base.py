"""What every place has in common."""

from __future__ import annotations

from abc import ABC, abstractmethod
from functools import cached_property
from typing import TYPE_CHECKING

from fiche._errors import FicheError
from fiche._remotes.cache import keep

if TYPE_CHECKING:
    from datetime import timedelta
    from pathlib import Path


class RemoteError(FicheError):
    """Raised when files from somewhere else can't be read."""


class Remote(ABC):
    """A folder somewhere else, to use in place of a folder of your own. Its files are only read.

    Git and File are two kinds. For another one, such as a folder in cloud storage, extend this
    class and say how to find out which version there is, and how to download it. fiche keeps each
    version on this computer, and asks for the latest one once in a program.
    """

    @property
    def max_age(self) -> timedelta | None:
        """How old the files may be before fiche looks for newer ones, or None to always look."""
        return None

    @property
    @abstractmethod
    def identity(self) -> str:
        """What tells this folder apart from all others, such as its full address. Never shown."""

    @abstractmethod
    def version(self) -> str:
        """What tells the files of now apart from those of another moment.

        Such as a date, a number or a hash. If you have it without a connection, return it without
        one: the files are then only downloaded if this computer doesn't have them.
        """

    @abstractmethod
    def name(self, version: str) -> str:
        """What messages show before the name of a file. Leave passwords out."""

    @abstractmethod
    def download(self, version: str, folder: Path) -> None:
        """Put the files of this version in an empty folder. Raise RemoteError if that fails."""

    @cached_property
    def path(self) -> Path:
        """Where the files are on this computer. Downloads them if they aren't there yet."""
        return keep(self)
