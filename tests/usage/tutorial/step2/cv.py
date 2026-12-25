from datetime import date
from typing import Annotated, Literal

from fiche import Key, Record, Ref, Store, slug


class Skill(Record, name="skills", files="data/skills.csv", extra="forbid"):
    id: Annotated[str, Key()]
    name: str


class Project(Record, name="projects", files="data/projects.yaml", sort="-started", extra="forbid"):
    id: Annotated[str, Key(slug("name"))]
    name: str
    status: Literal["planned", "active", "finished"]
    started: date
    skills: Annotated[list[str], Ref(Skill, on_delete="clear")] = []


store = Store(Project, Skill)
