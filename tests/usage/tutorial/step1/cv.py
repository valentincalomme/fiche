from datetime import date
from typing import Annotated, Literal

from fiche import Key, Record, Store


class Project(Record, name="projects", files="data/projects.yaml", extra="forbid"):
    id: Annotated[str, Key()]
    name: str
    status: Literal["planned", "active", "finished"]
    started: date


store = Store(Project)
