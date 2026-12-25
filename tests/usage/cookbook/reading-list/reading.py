from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, Field, HttpUrl

from fiche import Collection, Store, Unique


class Bookmark(BaseModel, extra="forbid"):
    url: Annotated[HttpUrl, Unique()]
    title: str
    status: Literal["to read", "read"] = "to read"
    added: date = Field(default_factory=date.today)


store = Store(
    bookmarks=Collection(
        Bookmark,
        "reading/*.yaml",
        sort="-added",
        new_records="reading/inbox.yaml",
    )
)
