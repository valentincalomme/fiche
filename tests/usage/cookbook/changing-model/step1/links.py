from typing import Annotated

from pydantic import HttpUrl

from fiche import Record, Store, Unique

store = Store("data")


@store.collection("links/*.yaml")
class Link(Record, extra="forbid"):
    title: str
    url: Annotated[HttpUrl, Unique()]
    category: str
    tags: list[str] = []
    language: str = "en"
