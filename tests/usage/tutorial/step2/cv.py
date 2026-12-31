from datetime import date
from typing import Annotated, Literal

from fiche import Key, Record, Ref, Store, slug

store = Store("data")


@store.collection("skills.csv")
class Skill(Record, extra="forbid"):
    id: Annotated[str, Key()]
    name: str


@store.collection("projects.yaml", sort="-started")
class Project(Record, extra="forbid"):
    id: Annotated[str, Key(slug("name"))]
    name: str
    status: Literal["planned", "active", "finished"]
    started: date
    skills: Annotated[list[str], Ref(Skill, on_delete="clear")] = []
