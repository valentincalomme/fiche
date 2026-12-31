from datetime import date
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, HttpUrl

from fiche import Headings, Key, Record, Ref, Store, Unique, slug

store = Store(Path(__file__).parent / "data")


@store.collection("skills.yaml", must_be_referenced=True)
class Skill(Record):
    id: Annotated[str, Key()]
    name: str


@store.collection("projects/**/*.yaml", sort="-started")
class Project(Record):
    # Leave the ID out, and `fiche check --fix` adds it.
    id: Annotated[str, Key(slug("name"))]
    name: str
    summary: str = Field(description="One sentence, shown on the projects page.")
    status: Literal["planned", "active", "finished"]
    started: date
    skills: Annotated[list[str], Ref(Skill, on_delete="clear")] = []


@store.collection("certifications.csv")
class Certification(Record):
    id: Annotated[str, Key()]
    name: str
    issuer: str
    issued: date
    expires: date | None = None


@store.collection("links/**/*.yaml", sort="title")
class Link(Record):
    title: str
    url: Annotated[HttpUrl, Unique()]
    category: str
    tags: list[str] = []


@store.collection("notes/*.md", body="content")
class Note(Record):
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
