from pydantic import HttpUrl

from fiche import Record, Store

prod = Store("data/prod")
dev = prod.at("data/dev")


@prod.collection("links.yaml")
class Link(Record):
    title: str
    url: HttpUrl
