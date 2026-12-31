from pydantic import BaseModel

from fiche import Store


class Country(BaseModel):
    code: str
    name: str


store = Store("data")
store.add(Country, "visited.csv", name="visited", key="code")
store.add(Country, "planned.csv", name="planned", key="code", sort="name")
