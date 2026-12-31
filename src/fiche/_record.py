"""A base class for models that say themselves where their records are."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any, ClassVar, Unpack

from pydantic import BaseModel, ConfigDict

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

# These belong to one set of files, so a subclass doesn't inherit them.
ABOUT_FILES = ("name", "files", "at", "new_records")


class Record(BaseModel):
    """A Pydantic model whose class arguments say which files hold its records.

    class Skill(Record, name="skills", files="data/skills.csv", sort="name"): ...

    Give the class to a Store. Without `name`, it's called after the class: "skill". The other
    arguments are those of Collection, and Pydantic's own, such as extra="forbid", still work.
    A subclass inherits all of them, except those about the files themselves: name, files, at
    and new_records.
    """

    __fiche__: ClassVar[dict[str, Any]] = {}

    def __init_subclass__(
        cls,
        *,
        name: str | None = None,
        files: str | None = None,
        root: str | Path | None = None,
        unique: bool | str | Sequence[str] | None = None,
        at: str | None = None,
        body: str | None = None,
        must_be_referenced: bool | None = None,
        new_records: str | None = None,
        sort: str | Sequence[str] | None = None,
        populate_defaults: bool | None = None,
        **config: Unpack[ConfigDict],
    ) -> None:
        # Pydantic has already taken out its own arguments.
        if config:
            raise TypeError(f"{cls.__name__} has unknown arguments: {', '.join(config)}")
        super().__init_subclass__()
        given = {
            "name": name,
            "files": files,
            "root": root,
            "unique": unique,
            "at": at,
            "body": body,
            "must_be_referenced": must_be_referenced,
            "new_records": new_records,
            "sort": sort,
            "populate_defaults": populate_defaults,
        }
        settings: dict[str, Any] = {}
        for base in reversed(cls.__mro__[1:]):
            inherited = vars(base).get("__fiche__", {})
            settings |= {k: v for k, v in inherited.items() if k not in ABOUT_FILES}
        cls.__fiche__ = settings | {k: v for k, v in given.items() if v is not None}


def settings_of(model: type[BaseModel]) -> dict[str, Any]:
    """The class arguments of a model, which only a Record has."""
    return model.__fiche__ if issubclass(model, Record) else {}


def name_of(model: type[BaseModel]) -> str:
    """What the collection of a model is called: "reading_list" for ReadingList."""
    name: str | None = settings_of(model).get("name")
    return name or re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", model.__name__).lower()
