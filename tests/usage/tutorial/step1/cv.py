from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel

from fiche import Key, Store

store = Store("data")


@store.collection("projects.yaml", name="projects")
class Project(BaseModel, extra="forbid"):
    id: Annotated[str, Key()]
    name: str
    status: Literal["planned", "active", "finished"]
    started: date
