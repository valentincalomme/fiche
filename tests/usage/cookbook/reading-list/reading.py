from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, Field, HttpUrl

from fiche import Store, Unique

store = Store("reading")


@store.collection("*.yaml", name="bookmarks", sort="-added", new_records="inbox.yaml")
class Bookmark(BaseModel, extra="forbid"):
    url: Annotated[HttpUrl, Unique()]
    title: str
    status: Literal["to read", "read"] = "to read"
    added: date = Field(default_factory=date.today)
