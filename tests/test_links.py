from pathlib import Path
from typing import Annotated, Any

import pytest
from pydantic import BaseModel

from fiche import Collection, Ref, Store
from fiche.__main__ import main
from fiche._files import dump, edit, parse
from fiche._fix import write
from fiche._links import plan_delete, plan_prune, plan_rename
from fiche._move import MoveError


class Skill(BaseModel, extra="forbid"):
    id: str


class Project(BaseModel, extra="forbid"):
    id: str
    name: str = ""
    skills: Annotated[list[str], Ref("skills", on_delete="clear")] = []
    parent: Annotated[str, Ref("projects")] | None = None


class Task(BaseModel, extra="forbid"):
    id: int
    project: Annotated[str, Ref("projects", on_delete="cascade")]
    reviewer: Annotated[str, Ref("people", on_delete="clear")] | None = None


class Person(BaseModel, extra="forbid"):
    id: str


PROJECTS = """\
# About this file

# The old one
- id: old  # short
  name: Old
  skills:
    - python  # main
    - git
- id: new
  name: "New"
  skills: [git, python]
"""


@pytest.fixture
def store(tmp_path: Path) -> Store:
    (tmp_path / "skills.yaml").write_text("- id: python\n- id: git\n")
    (tmp_path / "projects.yaml").write_text(PROJECTS)
    (tmp_path / "tasks.csv").write_text('id,project,reviewer\n1,"old",ann\n2,new,\n')
    (tmp_path / "people").mkdir()
    (tmp_path / "people" / "ann.toml").write_text('id = "ann"\n')
    (tmp_path / "people" / "bob.toml").write_text('id = "bob" # hi\n')
    return Store(
        skills=Collection(Skill, "skills.yaml", root=tmp_path, key="id", must_be_referenced=True),
        projects=Collection(Project, "projects.yaml", root=tmp_path, key="id"),
        tasks=Collection(Task, "tasks.csv", root=tmp_path, key="id"),
        people=Collection(Person, "people/*.toml", root=tmp_path, key="id"),
    )


def test_rename_changes_every_link(store: Store, tmp_path: Path) -> None:
    renaming = plan_rename(store, "projects", "old", "older")
    assert [(e.name, e.label) for e in renaming.linked] == [("tasks", "1")]
    write(renaming.changes)
    text = (tmp_path / "projects.yaml").read_text()
    assert text == PROJECTS.replace("id: old ", "id: older ")
    assert (tmp_path / "tasks.csv").read_text() == "id,project,reviewer\n1,older,ann\n2,new,\n"

    write(plan_rename(store, "skills", "python", "py").changes)
    assert (tmp_path / "projects.yaml").read_text() == text.replace("python", "py")
    assert store.check() == []


def test_rename_moves_a_file_named_after_the_record(store: Store, tmp_path: Path) -> None:
    write(plan_rename(store, "people", "bob", "rob").changes)
    assert not (tmp_path / "people" / "bob.toml").exists()
    assert (tmp_path / "people" / "rob.toml").read_text() == 'id = "rob" # hi\n'
    with pytest.raises(MoveError, match="can't be used in a file name"):
        plan_rename(store, "people", "rob", "../rob")


def test_rename_refusals(store: Store) -> None:
    for new, message in (("new", "already has"), ("old", "already called")):
        with pytest.raises(MoveError, match=message):
            plan_rename(store, "projects", "old", new)
    with pytest.raises(MoveError, match="no record 'nope'"):
        plan_rename(store, "projects", "nope", "x")
    with pytest.raises(MoveError, match="can't be used"):
        plan_rename(store, "tasks", "1", "one")


def test_rename_keeps_the_type_of_a_key(tmp_path: Path) -> None:
    class Node(BaseModel):
        id: int
        up: Annotated[int, Ref("nodes")] | None = None

    (tmp_path / "n.json").write_text('[{"id": 1, "up": 1}, {"id": 2, "up": 1}]')
    nodes = Store(nodes=Collection(Node, "n.json", root=tmp_path, key="id"))
    write(plan_rename(nodes, "nodes", "1", "3").changes)
    assert (tmp_path / "n.json").read_text() == '[{"id": 3, "up": 3}, {"id": 2, "up": 3}]'


def test_rename_in_nested_data(tmp_path: Path) -> None:
    class Step(BaseModel):
        who: Annotated[str, Ref("people")]

    class Plan(BaseModel):
        steps: list[Step]
        roles: dict[str, Annotated[str, Ref("people")]] = {}
        team: Annotated[set[str], Ref("people")] = set()

    (tmp_path / "p.yaml").write_text("- id: ann\n- id: bob\n- id: cy\n")
    text = (
        "- steps:\n    - who: bob  # first\n    - {who: ann}\n"
        "  roles: {ann: ann, lead: 'bob'}\n  team: [cy, bob, ann]\n"
    )
    (tmp_path / "plan.yaml").write_text(text)
    both = Store(
        people=Collection(Person, "p.yaml", root=tmp_path, key="id"),
        plans=Collection(Plan, "plan.yaml", root=tmp_path),
    )
    write(plan_rename(both, "people", "bob", "b, c").changes)
    assert (tmp_path / "plan.yaml").read_text() == (
        "- steps:\n    - who: 'b, c'  # first\n    - {who: ann}\n"
        "  roles: {ann: ann, lead: 'b, c'}\n  team: [cy, 'b, c', ann]\n"
    )


def test_delete_follows_the_rules(store: Store, tmp_path: Path) -> None:
    deletion = plan_delete(store, "projects", ["old"])
    assert [(e.name, e.label) for e in deletion.deleted] == [("projects", "old"), ("tasks", "1")]
    write(deletion.changes)
    assert (tmp_path / "projects.yaml").read_text() == (
        '# About this file\n\n- id: new\n  name: "New"\n  skills: [git, python]\n'
    )
    assert (tmp_path / "tasks.csv").read_text() == "id,project,reviewer\n2,new,\n"

    deletion = plan_delete(store, "skills", ["git"])
    assert [e.label for e in deletion.cleared] == ["new"]
    write(deletion.changes)
    assert "skills: [python]\n" in (tmp_path / "projects.yaml").read_text()
    assert store.check() == []


def test_delete_clears_fields(store: Store, tmp_path: Path) -> None:
    write(plan_delete(store, "people", ["ann"]).changes)
    assert not (tmp_path / "people" / "ann.toml").exists()
    assert (tmp_path / "tasks.csv").read_text() == "id,project,reviewer\n1,old,\n2,new,\n"

    write(plan_delete(store, "skills", ["python", "git"]).changes)
    text = (tmp_path / "projects.yaml").read_text()
    assert "  name: Old\n  skills: []\n- id: new" in text
    assert (tmp_path / "skills.yaml").read_text() == "[]\n"


def test_delete_is_restricted_by_default(store: Store, tmp_path: Path) -> None:
    file = tmp_path / "projects.yaml"
    file.write_text(PROJECTS + "  parent: old\n")
    with pytest.raises(MoveError, match="parent refers to old"):
        plan_delete(store, "projects", ["old"])
    assert len(plan_delete(store, "projects", ["old", "new"]).deleted) == 4


def test_delete_reports_what_becomes_unused(store: Store, tmp_path: Path) -> None:
    file = tmp_path / "projects.yaml"
    file.write_text(PROJECTS.replace("[git, python]", "[git]"))
    assert plan_delete(store, "projects", ["old"]).unused == ["skills python"]


def test_prune(store: Store, tmp_path: Path) -> None:
    assert plan_prune(store).changes == []
    (tmp_path / "projects.yaml").write_text("- {id: new, skills: [git, rust], parent: gone}\n")
    deletion = plan_prune(store)
    assert {(e.name, e.label) for e in deletion.deleted} == {("tasks", "1"), ("skills", "python")}
    assert [e.reason for e in deletion.cleared] == ["skills.1 refers to rust"]
    assert [e.reason for e in deletion.left] == ["parent refers to gone"]
    write(deletion.changes)
    assert [p.message for p in store.check()] == ["parent: 'gone' is not in projects"]


def test_prune_needs_every_file(store: Store, tmp_path: Path) -> None:
    (tmp_path / "projects.yaml").unlink()
    with pytest.raises(MoveError, match="no files match"):
        plan_prune(store)
    (tmp_path / "projects.yaml").write_text("- {id: 1}\n")
    with pytest.raises(MoveError, match="fix these first"):
        plan_prune(store)


@pytest.mark.parametrize("suffix", [".yaml", ".toml", ".json", ".jsonc", ".jsonl", ".csv", ".tsv"])
def test_edit_every_format(suffix: str) -> None:
    path = Path(f"a{suffix}")
    old: list[Any] = [{"id": "a", "n": "x"}, {"id": "b", "n": "y"}, {"id": "c", "n": "z"}]
    text = dump(path, old, "items", None, many=True)

    def read(text: str) -> list[Any]:
        return [raw for _, raw in parse(path, text, "items", None)]

    assert edit(path, text, "items", None, old) == text
    new = [{"id": "é, #", "n": "x"}, None, {"id": "c"}]
    assert read(edit(path, text, "items", None, new)) == [new[0], new[2]]
    assert read(edit(path, text, "items", None, [None, None, None])) == []


def test_edit_toml_keeps_comments() -> None:
    first = '# top\n\n[[t]] # one\nid = "a # b" # note\ntags = [\n  "x",\n  "y",\n]\n'
    text = first + '\n# two\n[[t]]\nid = "c"\n'
    old = [raw for _, raw in parse(Path("a.toml"), text, "t", None)]
    new = [{"id": "z", "tags": ["y"]}, old[1]]
    assert edit(Path("a.toml"), text, "t", None, new) == (
        '# top\n\n[[t]] # one\nid = "z" # note\ntags = ["y"]\n\n# two\n[[t]]\nid = "c"\n'
    )
    assert edit(Path("a.toml"), text, "t", None, [old[0], None]).rstrip() == first.rstrip()


def test_edit_markdown_front_matter() -> None:
    text = "---\nproject: old # why\ntitle: T\n---\n# project: old\n"
    new = {"title": "T", "text": "# project: old\n"}
    assert edit(Path("a.md"), text, None, "text", [new]) == "---\ntitle: T\n---\n# project: old\n"
    new = {"project": "new", **new}
    assert edit(Path("a.md"), text, None, "text", [new]) == text.replace("old #", "new #")


def test_commands_ask_first(
    store: Store,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr("fiche.__main__._load_store", lambda path: store)
    command = ["delete", "projects", "old", "--store", "x.py"]
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    assert main(command) == 1
    assert "pass --yes" in capsys.readouterr().err
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda prompt: "")
    assert main(command) == 1
    assert (tmp_path / "projects.yaml").read_text() == PROJECTS
    assert main([*command, "--dry-run"]) == 0
    assert (tmp_path / "projects.yaml").read_text() == PROJECTS
    assert main([*command, "--yes"]) == 0
    assert "delete tasks 1" in capsys.readouterr().out
    assert main(["rename", "projects", "new", "newer", "--yes", "--store", "x.py"]) == 0
    assert main(["prune", "--store", "x.py"]) == 0


def test_on_delete_is_checked() -> None:
    with pytest.raises(ValueError, match="on_delete"):
        Ref("projects", on_delete="casade")  # ty: ignore[invalid-argument-type]
