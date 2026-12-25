from typing import Literal

from pydantic import BaseModel, HttpUrl

from fiche import Collection, Store


class Link(BaseModel, extra="forbid"):
    title: str
    url: HttpUrl
    topic: Literal["python", "websites"]
    tags: list[str] = []
    language: str = "en"


store = Store(links=Collection(Link, "data/links/*.yaml", unique="url"))
