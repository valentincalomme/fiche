from pydantic import BaseModel, HttpUrl

from fiche import Collection, Store


class Link(BaseModel, extra="forbid"):
    title: str
    url: HttpUrl
    tags: list[str] = []


store = Store(links=Collection(Link, "links.yaml", unique="url"))
