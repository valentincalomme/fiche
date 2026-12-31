from typing import Annotated

from pydantic import BaseModel, HttpUrl

from fiche import Store, Unique

store = Store("data")


@store.collection("links/*.yaml", name="links")
class Link(BaseModel, extra="forbid"):
    title: str
    url: Annotated[HttpUrl, Unique()]
    category: str
    tags: list[str] = []
    language: str = "en"
