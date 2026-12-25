from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel

from fiche import Collection, Key, Store


class Project(BaseModel, extra="forbid"):
    id: Annotated[str, Key()]
    name: str
    status: Literal["planned", "active", "finished"]
    started: date


store = Store(
    projects=Collection(Project, "data/projects.yaml"),
)
