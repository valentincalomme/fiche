from typing import Annotated, Literal

from pydantic import HttpUrl

from fiche import Record, Store, Unique

store = Store("data")


@store.collection("links/*.yaml")
class Link(Record, extra="forbid"):
    title: str
    url: Annotated[HttpUrl, Unique()]
    topic: Literal["python", "websites"]
    tags: list[str] = []
    language: str = "en"
