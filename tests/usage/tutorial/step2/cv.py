from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel

from fiche import Key, Ref, Store, slug

store = Store("data")


@store.collection("skills.csv", name="skills")
class Skill(BaseModel, extra="forbid"):
    id: Annotated[str, Key()]
    name: str


@store.collection("projects.yaml", name="projects", sort="-started")
class Project(BaseModel, extra="forbid"):
    id: Annotated[str, Key(slug("name"))]
    name: str
    status: Literal["planned", "active", "finished"]
    started: date
    skills: Annotated[list[str], Ref(Skill, on_delete="clear")] = []
