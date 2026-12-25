from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel

from fiche import Collection, Key, Ref, Store, slug


class Skill(BaseModel, extra="forbid"):
    id: Annotated[str, Key()]
    name: str


class Project(BaseModel, extra="forbid"):
    id: Annotated[str, Key(slug("name"))]
    name: str
    status: Literal["planned", "active", "finished"]
    started: date
    skills: Annotated[list[str], Ref("skills", on_delete="clear")] = []


store = Store(
    projects=Collection(Project, "data/projects.yaml", sort="-started"),
    skills=Collection(Skill, "data/skills.csv"),
)
