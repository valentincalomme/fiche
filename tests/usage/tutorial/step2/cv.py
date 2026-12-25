from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel

from fiche import Collection, Ref, Store, slug


class Skill(BaseModel, extra="forbid"):
    id: str
    name: str


class Project(BaseModel, extra="forbid"):
    id: str
    name: str
    status: Literal["planned", "active", "finished"]
    started: date
    skills: Annotated[list[str], Ref("skills", on_delete="clear")] = []


store = Store(
    projects=Collection(
        Project,
        "data/projects.yaml",
        key="id",
        generate=slug("name"),
        sort="-started",
    ),
    skills=Collection(Skill, "data/skills.csv", key="id"),
)
