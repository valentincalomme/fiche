from typing import Annotated

from fiche import Collection, Git, Key, Record, Ref, Store


class Tag(Record):
    id: Annotated[str, Key()]
    description: str


shared = Git("https://github.com/someone/shared-lists")
store = Store("data", tags=Collection(Tag, "tags.yaml", root=shared))


@store.collection("links.yaml")
class Link(Record):
    url: str
    tags: Annotated[list[str], Ref("tags")] = []
