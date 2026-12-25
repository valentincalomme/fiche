from pydantic import BaseModel

from fiche import Collection, Store


class Country(BaseModel):
    code: str
    name: str


store = Store(
    visited=Collection(Country, "data/visited.csv", key="code"),
    planned=Collection(Country, "data/planned.csv", key="code", sort="name"),
)
