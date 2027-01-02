from typing import Annotated

from fiche import Git, Key, Record, Ref, Store

store = Store("data")
shared = Git("https://github.com/someone/shared-lists")


@store.collection("tags.yaml", root=shared)
class Tag(Record):
    id: Annotated[str, Key()]
    description: str


@store.collection("links.yaml")
class Link(Record):
    url: str
    tags: Annotated[list[str], Ref(Tag)] = []
