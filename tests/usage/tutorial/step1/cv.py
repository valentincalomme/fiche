from datetime import date
from typing import Literal

from pydantic import BaseModel

from fiche import Collection, Store


class Project(BaseModel, extra="forbid"):
    id: str
    name: str
    status: Literal["planned", "active", "finished"]
    started: date


store = Store(
    projects=Collection(Project, "data/projects.yaml", key="id"),
)
