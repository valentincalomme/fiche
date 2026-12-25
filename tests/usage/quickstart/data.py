from typing import Annotated

from pydantic import BaseModel, HttpUrl

from fiche import Collection, Store, Unique


class Link(BaseModel, extra="forbid"):
    title: str
    url: Annotated[HttpUrl, Unique()]
    tags: list[str] = []


store = Store(links=Collection(Link, "links.yaml"))
