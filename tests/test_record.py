import sqlite3
from pathlib import Path
from typing import Annotated, Any

import pytest
from pydantic import BaseModel, ValidationError

from fiche import Collection, CollectionError, Key, Record, Ref, Store, Unique, slug
from fiche.__main__ import main

MODELS = """
from __future__ import annotations
from typing import Annotated
from fiche import Collection, Key, Record, Ref, Store, slug

class Project(Record, name="projects", files="projects/*.yaml", sort="name", extra="forbid"):
    id: Annotated[str, Key(slug("name"))]
    name: str
    skills: Annotated[list[str], Ref(Skill, on_delete="clear")] = []

class Skill(Record, name="skills", files="skills.csv"):
    id: Annotated[str, Key()]
    projects: Annotated[list[str], Ref(Project)] = []
"""


@pytest.fixture
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "models.py").write_text(MODELS)
    (tmp_path / "pyproject.toml").write_text('[tool.fiche]\nstore = "models.py"\n')
    (tmp_path / "projects").mkdir()
    (tmp_path / "projects/a.yaml").write_text("- {id: site, name: Site, skills: [python]}\n")
    (tmp_path / "skills.csv").write_text("id\npython\ngit\n")
    return tmp_path


def test_commands_without_a_store(folder: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["check"]) == 0
    assert main(["rename", "skills", "python", "py", "--yes"]) == 0
    assert "skills: [py]" in (folder / "projects/a.yaml").read_text()
    assert main(["delete", "skills", "py", "--yes"]) == 0
    assert "py" not in (folder / "projects/a.yaml").read_text()
    assert main(["convert", "skills", "--to", "yaml"]) == 0
    out = capsys.readouterr().out
    assert 'now set files="skills.yaml" on Skill in models.py' in out


def test_a_class_that_is_not_in_the_store(folder: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (folder / "models.py").write_text(
        MODELS + "\nclass Extra(Record, files='x.yaml'): ...\nstore = Store(Project, Skill)\n"
    )
    with pytest.raises(SystemExit):
        main(["check"])
    assert "Extra is not in the Store" in capsys.readouterr().err


class Skill(Record, name="skills", files="skills.csv", extra="forbid"):
    id: Annotated[str, Key()]


class Job(Record, files="jobs.yaml", unique=["name", "files"], sort="-name", title="A job"):
    # Fields can have the names of class arguments.
    name: str
    files: int = 0
    skill: Annotated[str, Ref(Skill)] | None = None


def test_class_arguments(folder: Path) -> None:
    (folder / "jobs.yaml").write_text("- {name: B, skill: git}\n- {name: A, skill: nope}\n")
    store = Store(Skill, Job)
    assert list(store.collections) == ["skills", "job"]
    assert store.collections["job"].sort == ("-name",)
    assert store.collections["job"].unique == (("name", "files"),)
    assert Job.model_config == {"title": "A job"}
    assert [str(p) for p in store.check()] == [
        "jobs.yaml: record 2: skill: 'nope' is not in skills"
    ]
    (folder / "jobs.yaml").write_text("- {name: B, skill: git}\n")
    data = store.load()
    job = data[Job][0]
    assert job.name == "B"  # ty knows that this is a Job
    assert data[Job] is data["job"]
    data.to_sqlite("data.db")
    database = sqlite3.connect("data.db")
    assert database.execute("SELECT skill FROM job").fetchall() == [("git",)]
    database.close()
    with pytest.raises(ValidationError):
        # The mistake is the point
        # ty: ignore[unknown-argument]
        Skill(id="a", other=1)


def test_inheritance() -> None:
    class Base(Record, root="data", extra="forbid", sort="id"):
        id: Annotated[str, Key(slug("name"))]
        name: str

    class Page(Base, name="pages", files="pages/*.md", new_records="pages/{id}.md", body="text"):
        text: str

    class Draft(Page, files="drafts/*.md", sort="name"): ...

    pages, drafts = Store(Page, Draft).collections.values()
    assert (pages.root, pages.key, pages.sort, pages.body) == (Path("data"), "id", ("id",), "text")
    assert list(Store(Page, Draft).collections) == ["pages", "draft"]
    assert (drafts.pattern, drafts.new_records) == ("drafts/*.md", None)
    assert (drafts.root, drafts.sort, drafts.body) == (Path("data"), ("name",), "text")
    with pytest.raises(TypeError, match="Base doesn't say which files hold its records"):
        Store(Base)


def test_a_collection_of_a_record_class() -> None:
    class Tag(Record, files="tags.yaml", new_records="tags.yaml", must_be_referenced=True):
        id: Annotated[str, Key()]
        name: Annotated[str, Unique()]

    other = Collection(Tag, "more/*.yaml", must_be_referenced=False, generate=slug("name"))
    assert (other.pattern, other.new_records) == ("more/*.yaml", None)
    assert not other.must_be_referenced
    assert Collection(Tag).must_be_referenced


def test_one_model_in_two_collections(folder: Path) -> None:
    old = Collection(Skill, "old.csv")
    (folder / "old.csv").write_text("id\ncobol\n")
    (folder / "jobs.yaml").write_text("- {name: B, skill: git}\n")
    with pytest.raises(TypeError, match="job refers to Skill, used by skills and old: name one"):
        Store(Skill, Job, old=old)
    data = Store(Skill, old=old).load()
    assert data[old][0].id == "cobol"
    with pytest.raises(KeyError, match="used by skills and old"):
        data[Skill]


def test_ref_to_a_plain_model(folder: Path) -> None:
    class Person(BaseModel):
        id: str

    class Task(BaseModel):
        who: Annotated[list[str], Ref(Person)]

    (folder / "people.yaml").write_text("- id: ann\n")
    (folder / "tasks.yaml").write_text("- who: [ann, bob]\n")
    tasks = Collection(Task, "tasks.yaml")
    store = Store(people=Collection(Person, "people.yaml", key="id"), tasks=tasks)
    with pytest.raises(CollectionError, match=r"who.1: 'bob' is not in people"):
        store.load()
    with pytest.raises(TypeError, match="tasks refers to Person, but no collection in this store"):
        Store(tasks=tasks)
    with pytest.raises(TypeError, match="tasks refers to 'people', which has no key"):
        Store(people=Collection(Person, "people.yaml"), tasks=tasks)


def test_mistakes() -> None:
    with pytest.raises(TypeError, match="Bad has unknown arguments: fils"):

        class Bad(Record, fils="x.yaml"):
            pass

    with pytest.raises(TypeError, match="two collections are called 'skills'"):
        Store(Skill, skills=Collection(Skill, "x.csv"))
    plain: Any = BaseModel
    with pytest.raises(TypeError, match="is not a Record class"):
        Store(plain)
    wrong: Any = 3
    with pytest.raises(TypeError, match="takes a model or the name"):
        Ref(wrong)


def test_a_type_that_is_not_defined_yet() -> None:
    class Early(BaseModel):
        # That it doesn't exist is the point
        # ty: ignore[unresolved-reference]
        # For Ruff too
        # ruff: ignore[undefined-name]
        later: "Later"

    with pytest.raises(TypeError, match="Early uses Later, which isn't defined yet"):
        Collection(Early, "*")
