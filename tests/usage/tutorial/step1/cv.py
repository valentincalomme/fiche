from datetime import date
from typing import Annotated, Literal

from fiche import Key, Record, Store

store = Store("data")


@store.collection("projects.yaml")
class Project(Record, extra="forbid"):
    id: Annotated[str, Key()]
    name: str
    status: Literal["planned", "active", "finished"]
    started: date
