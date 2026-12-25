from datetime import date
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, HttpUrl

from fiche import Headings, Key, Record, Ref, Store, Unique, slug

DATA = Path(__file__).parent / "data"


class Entry(Record, root=DATA, extra="forbid"):
    """What the classes below have in common."""


class Skill(Entry, name="skills", files="skills.yaml", must_be_referenced=True):
    id: Annotated[str, Key()]
    name: str


class Project(Entry, name="projects", files="projects/**/*.yaml", sort="-started"):
    # Leave the ID out, and `fiche check --fix` adds it.
    id: Annotated[str, Key(slug("name"))]
    name: str
    summary: str = Field(description="One sentence, shown on the projects page.")
    status: Literal["planned", "active", "finished"]
    started: date
    skills: Annotated[list[str], Ref(Skill, on_delete="clear")] = []


class Certification(Entry, name="certifications", files="certifications.csv"):
    id: Annotated[str, Key()]
    name: str
    issuer: str
    issued: date
    expires: date | None = None


class Link(Entry, name="links", files="links/**/*.yaml", sort="title"):
    title: str
    url: Annotated[HttpUrl, Unique()]
    category: str
    tags: list[str] = []


class Note(Entry, name="notes", files="notes/*.md", body="content"):
    title: str
    published: date
    project: Annotated[str, Ref(Project)] | None = None
    content: Annotated[str, Headings("# *", "*", "## What I learned")]


store = Store(Project, Certification, Skill, Link, Note)

if __name__ == "__main__":
    data = store.load()

    projects = data[Project]
    print(projects.get("recipe-site").name)
    print([p.name for p in projects.where(status="finished")])

    certifications = data[Certification]
    print([c.name for c in certifications.where(lambda c: c.expires is None)])

    link = data[Link][0]
    print(link.title, "from", data[Link].source(link).path.name)
