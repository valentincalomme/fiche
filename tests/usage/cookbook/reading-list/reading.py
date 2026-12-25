from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, HttpUrl

from fiche import Collection, Store


class Bookmark(BaseModel, extra="forbid"):
    url: HttpUrl
    title: str
    status: Literal["to read", "read"] = "to read"
    added: date = Field(default_factory=date.today)


store = Store(
    bookmarks=Collection(
        Bookmark,
        "reading/*.yaml",
        unique="url",
        sort="-added",
        new_records="reading/inbox.yaml",
    )
)
