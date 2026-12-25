from datetime import date
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, Field, HttpUrl

from fiche import Collection, Headings, Key, Ref, Store, Unique, slug

DATA = Path(__file__).parent / "data"


class Skill(BaseModel, extra="forbid"):
    id: Annotated[str, Key()]
    name: str


class Project(BaseModel, extra="forbid"):
    # Leave the ID out, and `fiche check --fix` adds it.
    id: Annotated[str, Key(slug("name"))]
    name: str
    summary: str = Field(description="One sentence, shown on the projects page.")
    status: Literal["planned", "active", "finished"]
    started: date
    skills: Annotated[list[str], Ref("skills", on_delete="clear")] = []


class Certification(BaseModel, extra="forbid"):
    id: Annotated[str, Key()]
    name: str
    issuer: str
    issued: date
    expires: date | None = None


class Link(BaseModel, extra="forbid"):
    title: str
    url: Annotated[HttpUrl, Unique()]
    category: str
    tags: list[str] = []


class Note(BaseModel, extra="forbid"):
    title: str
    published: date
    project: Annotated[str, Ref("projects")] | None = None
    content: Annotated[str, Headings("# *", "*", "## What I learned")]


PROJECTS = Collection(Project, "projects/**/*.yaml", root=DATA, sort="-started")
CERTIFICATIONS = Collection(Certification, "certifications.csv", root=DATA)
SKILLS = Collection(Skill, "skills.yaml", root=DATA, must_be_referenced=True)
LINKS = Collection(Link, "links/**/*.yaml", root=DATA, sort="title")
NOTES = Collection(Note, "notes/*.md", root=DATA, body="content")

store = Store(
    projects=PROJECTS,
    certifications=CERTIFICATIONS,
    skills=SKILLS,
    links=LINKS,
    notes=NOTES,
)

if __name__ == "__main__":
    data = store.load()

    projects = data[PROJECTS]
    print(projects.get("recipe-site").name)
    print([p.name for p in projects.where(status="finished")])

    certifications = data[CERTIFICATIONS]
    print([c.name for c in certifications.where(lambda c: c.expires is None)])

    link = data[LINKS][0]
    print(link.title, "from", data[LINKS].source(link).path.name)
