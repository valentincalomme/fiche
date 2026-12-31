from typing import Annotated

from pydantic import HttpUrl

from fiche import Record, Store, Unique

store = Store()


@store.collection("links.yaml")
class Link(Record, extra="forbid"):
    title: str
    url: Annotated[HttpUrl, Unique()]
    tags: list[str] = []
