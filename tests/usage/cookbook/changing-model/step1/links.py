from pydantic import BaseModel, HttpUrl

from fiche import Collection, Store


class Link(BaseModel, extra="forbid"):
    title: str
    url: HttpUrl
    category: str
    tags: list[str] = []
    language: str = "en"


store = Store(links=Collection(Link, "data/links/*.yaml", unique="url"))
