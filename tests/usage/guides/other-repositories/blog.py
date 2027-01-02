from typing import Annotated

from fiche import Git, Key, Record, Store

store = Store("data")


@store.collection("posts/*.md", body="text")
class Post(Record):
    id: Annotated[str, Key()]
    title: str
    tags: list[str] = []
    text: str


other = store.at(Git("https://github.com/someone/blog-b", "data"))
