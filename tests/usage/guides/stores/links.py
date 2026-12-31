from pydantic import BaseModel, HttpUrl

from fiche import Store

prod = Store("data/prod")
dev = prod.at("data/dev")


@prod.collection("links.yaml", name="links")
class Link(BaseModel, extra="forbid"):
    title: str
    url: HttpUrl
