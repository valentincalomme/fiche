from datetime import date
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, Field, HttpUrl

from fiche import Headings, Key, Ref, Store, Unique, slug

store = Store(Path(__file__).parent / "data")


class Entry(BaseModel, extra="forbid"):
    """What the classes below have in common."""


@store.collection("skills.yaml", name="skills", must_be_referenced=True)
class Skill(Entry):
    id: Annotated[str, Key()]
    name: str


@store.collection("projects/**/*.yaml", name="projects", sort="-started")
class Project(Entry):
    # Leave the ID out, and `fiche check --fix` adds it.
    id: Annotated[str, Key(slug("name"))]
    name: str
    summary: str = Field(description="One sentence, shown on the projects page.")
    status: Literal["planned", "active", "finished"]
    started: date
    skills: Annotated[list[str], Ref(Skill, on_delete="clear")] = []


@store.collection("certifications.csv", name="certifications")
class Certification(Entry):
    id: Annotated[str, Key()]
    name: str
    issuer: str
    issued: date
    expires: date | None = None


@store.collection("links/**/*.yaml", name="links", sort="title")
class Link(Entry):
    title: str
    url: Annotated[HttpUrl, Unique()]
    category: str
    tags: list[str] = []


@store.collection("notes/*.md", name="notes", body="content")
class Note(Entry):
    title: str
    published: date
    project: Annotated[str, Ref(Project)] | None = None
    content: Annotated[str, Headings("# *", "*", "## What I learned")]


if __name__ == "__main__":
    data = store.load()

    projects = data[Project]
    print(projects.get("recipe-site").name)
    print([p.name for p in projects.where(status="finished")])

    certifications = data[Certification]
    print([c.name for c in certifications.where(lambda c: c.expires is None)])

    link = data[Link][0]
    print(link.title, "from", data[Link].source(link).path.name)
