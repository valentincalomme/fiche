from typing import Annotated

from pydantic import HttpUrl

from fiche import Record, Store, Unique


class Link(Record, name="links", files="data/links/*.yaml", extra="forbid"):
    title: str
    url: Annotated[HttpUrl, Unique()]
    category: str
    tags: list[str] = []
    language: str = "en"


store = Store(Link)
