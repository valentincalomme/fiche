from pathlib import Path
from typing import Annotated, Any

import pytest
from pydantic import BaseModel, HttpUrl

from fiche import Collection, CollectionError, Ref, Store
from fiche._collection import Source
from fiche._move import plan_add


class Project(BaseModel):
    id: str
    parent: Annotated[str, Ref("projects")] | None = None


class Step(BaseModel):
    skill: Annotated[str, Ref("skills")]


class Task(BaseModel):
    id: str
    project_id: Annotated[str, Ref("projects")]
    skills: Annotated[list[str], Ref("skills")] = []
    steps: list[Step] = []


class Skill(BaseModel):
    id: str


class Link(BaseModel):
    url: HttpUrl | None = None
    folder: str = ""


def make(
    root: Path, *, projects: str, tasks: str = "[]", skills: str = "[]", orphans: bool = False
) -> Store:
    for name, text in (("projects", projects), ("tasks", tasks), ("skills", skills)):
        (root / f"{name}.yaml").write_text(text)
    return Store(
        projects=Collection(Project, "projects.yaml", root=root, key="id"),
        tasks=Collection(Task, "tasks.yaml", root=root, key="id"),
        skills=Collection(Skill, "skills.yaml", root=root, key="id", must_be_referenced=orphans),
    )


def messages(store: Store) -> list[str]:
    return [f"{p.path.name}, {p.where}, {p.message}" for p in store.check()]


def test_valid_links_load_with_their_types(tmp_path: Path) -> None:
    store = make(
        tmp_path, projects="[{id: a}, {id: b, parent: a}]", tasks="[{id: t, project_id: b}]"
    )
    data = store.load()
    assert data["tasks"].get("t").project_id == "b"
    projects: Collection[Project] = store.collections["projects"]
    assert data[projects].get("b").parent == "a"


def test_broken_links_wherever_they_are(tmp_path: Path) -> None:
    store = make(
        tmp_path,
        projects="[{id: a, parent: x}]",
        tasks="[{id: t, project_id: y, skills: [s, z], steps: [{skill: w}]}]",
        skills="[{id: s}]",
    )
    assert messages(store) == [
        "projects.yaml, record 1, parent: 'x' is not in projects",
        "tasks.yaml, record 1, project_id: 'y' is not in projects",
        "tasks.yaml, record 1, skills.1: 'z' is not in skills",
        "tasks.yaml, record 1, steps.0.skill: 'w' is not in skills",
    ]
    with pytest.raises(CollectionError):
        store.load()


def test_an_invalid_record_does_not_also_break_its_links(tmp_path: Path) -> None:
    store = make(tmp_path, projects="[{id: a, parent: 5}]", tasks="[{id: t, project_id: a}]")
    (problem,) = store.check()
    assert problem.message.startswith("parent")


def test_an_unreadable_file_does_not_also_break_links(tmp_path: Path) -> None:
    store = make(tmp_path, projects="[oops", tasks="[{id: t, project_id: a}]")
    assert len(store.check()) == 1


def test_records_that_must_be_referenced(tmp_path: Path) -> None:
    store = make(
        tmp_path,
        projects="[{id: a}]",
        tasks="[{id: t, project_id: a, skills: [s]}]",
        skills="[{id: s}, {id: unused}]",
        orphans=True,
    )
    assert messages(store) == ["skills.yaml, record 2, id: 'unused' is not used by any record"]


def test_referring_to_itself_is_not_being_used(tmp_path: Path) -> None:
    (tmp_path / "p.yaml").write_text("[{id: a, parent: a}, {id: b, parent: a}]")
    projects = Collection(Project, "p.yaml", root=tmp_path, key="id", must_be_referenced=True)
    (problem,) = Store(projects=projects).check()
    assert "'b' is not used" in problem.message


def test_store_definition_mistakes() -> None:
    tasks = Collection(Task, "t.yaml")
    with pytest.raises(TypeError, match="'projects', not in this store"):
        Store(tasks=tasks)
    with pytest.raises(TypeError, match="no key"):
        Store(projects=Collection(Project, "p.yaml"))
    with pytest.raises(TypeError, match="needs a key"):
        Collection(Skill, "s.yaml", must_be_referenced=True)


@pytest.mark.parametrize(
    ("unique", "duplicates"), [(False, 0), ("url", 2), (["url", "folder"], 1), (True, 1)]
)
def test_unique(tmp_path: Path, unique: bool | str | list[str], duplicates: int) -> None:
    (tmp_path / "a.csv").write_text("url,folder\nhttps://a.b,x\nhttps://a.b/,x\nhttps://a.b,y\n")
    problems = Collection(Link, "*.csv", root=tmp_path, unique=unique).check()
    assert len(problems) == duplicates


def test_missing_values_are_not_duplicates(tmp_path: Path) -> None:
    (tmp_path / "a.csv").write_text("url,folder\n,x\n,y\n")
    assert Collection(Link, "*.csv", root=tmp_path, unique="url").check() == []


def test_source(tmp_path: Path) -> None:
    (tmp_path / "a.yaml").write_text("[{id: one}, {id: two}]")
    records = Collection(Skill, "*.yaml", root=tmp_path, key="id").load()
    two = records.where(id="two")
    assert str(two.source(two[0])) == f"{tmp_path.as_posix()}/a.yaml, record 2"
    assert records.source(records.get("two")) == two.source(two[0])
    with pytest.raises(KeyError):
        records.source(Skill(id="one"))


def test_a_broken_link_suggests_the_closest_key(tmp_path: Path) -> None:
    store = make(
        tmp_path,
        projects="[{id: a}]",
        tasks="[{id: t, project_id: a, skills: [pyhton, cooking]}]",
        skills="[{id: python}, {id: markdown}]",
    )
    place = f"{tmp_path.as_posix()}/tasks.yaml: record 1 (line 1): "
    assert [str(p) for p in store.check()] == [
        f"{place}skills.0: 'pyhton' is not in skills, did you mean 'python'?",
        f"{place}skills.1: 'cooking' is not in skills",
    ]


def test_a_new_suggestion_is_not_a_new_problem(tmp_path: Path) -> None:
    store = make(
        tmp_path,
        projects="[{id: a}]",
        tasks="[{id: t, project_id: a, skills: [pyhton]}]",
        skills="- id: git\n",
    )
    new = ({"id": "python"}, Source(Path("new"), ""))
    assert plan_add(store, "skills", [new], typed=True).changes


def test_a_collection_of_another_store_is_not_in_the_data(tmp_path: Path) -> None:
    data = make(tmp_path, projects="[{id: a}]").load()
    with pytest.raises(KeyError, match="not in the store"):
        data[Collection(Project, "projects.yaml", root=tmp_path)]


class Part(BaseModel):
    skill: Annotated[str | None, Ref("skills")] = None
    parts: list["Part"] = []
    more: Any = None


def test_links_in_a_model_that_contains_itself(tmp_path: Path) -> None:
    (tmp_path / "skills.yaml").write_text("- id: a\n")
    (tmp_path / "parts.yaml").write_text(
        "- skill: a\n  more: {skill: x}\n  parts:\n    - skill:\n    - skill: b\n"
    )
    store = Store(
        skills=Collection(Skill, "skills.yaml", root=tmp_path, key="id"),
        parts=Collection(Part, "parts.yaml", root=tmp_path),
    )
    assert messages(store) == ["parts.yaml, record 1, parts.1.skill: 'b' is not in skills"]


def test_ref_takes_a_model(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)

    class Person(BaseModel):
        id: str

    class Task(BaseModel):
        who: Annotated[list[str], Ref(Person)]

    (tmp_path / "people.yaml").write_text("- id: ann\n")
    (tmp_path / "tasks.yaml").write_text("- who: [ann, bob]\n")
    tasks = Collection(Task, "tasks.yaml")
    store = Store(people=Collection(Person, "people.yaml", key="id"), tasks=tasks)
    with pytest.raises(CollectionError, match=r"who.1: 'bob' is not in people"):
        store.load()
    with pytest.raises(TypeError, match="tasks refers to Person, but no collection in this store"):
        Store(tasks=tasks)
    with pytest.raises(TypeError, match="tasks refers to 'people', which has no key"):
        Store(people=Collection(Person, "people.yaml"), tasks=tasks)


def test_ref_needs_a_model_or_a_name() -> None:
    wrong: Any = 3
    with pytest.raises(TypeError, match="takes a model or the name"):
        Ref(wrong)
