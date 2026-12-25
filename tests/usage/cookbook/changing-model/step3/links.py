from typing import Annotated, Literal

from pydantic import HttpUrl

from fiche import Record, Store, Unique


class Link(Record, name="links", files="data/links/*.yaml", extra="forbid"):
    title: str
    url: Annotated[HttpUrl, Unique()]
    topic: Literal["python", "websites"]
    tags: list[str] = []
    language: str = "en"


store = Store(Link)
