from datetime import date
from typing import Annotated, Literal

from pydantic import Field, HttpUrl

from fiche import Record, Store, Unique


class Bookmark(
    Record,
    name="bookmarks",
    files="reading/*.yaml",
    sort="-added",
    new_records="reading/inbox.yaml",
    extra="forbid",
):
    url: Annotated[HttpUrl, Unique()]
    title: str
    status: Literal["to read", "read"] = "to read"
    added: date = Field(default_factory=date.today)


store = Store(Bookmark)
