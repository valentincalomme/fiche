from typing import Annotated, Literal

from pydantic import BaseModel, HttpUrl

from fiche import Collection, Store, Unique


class Link(BaseModel, extra="forbid"):
    title: str
    url: Annotated[HttpUrl, Unique()]
    topic: Literal["python", "websites"]
    tags: list[str] = []
    language: str = "en"


store = Store(links=Collection(Link, "data/links/*.yaml"))
