from typing import Annotated, Literal

from pydantic import BaseModel, HttpUrl

from fiche import Store, Unique

store = Store("data")


@store.collection("links/*.yaml", name="links")
class Link(BaseModel, extra="forbid"):
    title: str
    url: Annotated[HttpUrl, Unique()]
    topic: Literal["python", "websites"]
    tags: list[str] = []
    language: str = "en"
