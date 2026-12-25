from typing import Annotated

from pydantic import HttpUrl

from fiche import Record, Store, Unique


class Link(Record, name="links", files="links.yaml", extra="forbid"):
    title: str
    url: Annotated[HttpUrl, Unique()]
    tags: list[str] = []


store = Store(Link)
