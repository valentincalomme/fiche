from datetime import date
from pathlib import Path
from typing import Annotated, Any

import pytest
from pydantic import BaseModel, BeforeValidator

from fiche import Collection, Key, Ref, Store
from fiche.__main__ import main
from fiche._files import dump, edit, parse
from fiche._fix import write
from fiche._links import plan_delete, plan_prune, plan_rename
from fiche._move import MoveError
from fiche._wizard import add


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


def test_rename_and_delete_a_markdown_record(tmp_path: Path) -> None:
    (tmp_path / "ann.md").write_text("---\nid: ann\n---\n")
    (tmp_path / "bob.md").write_text("---\nid: bob\n---\n")
    notes = Store(people=Collection(Person, "*.md", root=tmp_path, key="id"))
    write(plan_rename(notes, "people", "ann", "eve").changes)
    write(plan_delete(notes, "people", ["bob"]).changes)
    assert [p.name for p in tmp_path.iterdir()] == ["eve.md"]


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
        return [raw for *_, raw in parse(path, text, "items", None)]

    assert edit(path, text, "items", None, old) == text
    new = [{"id": "é, #", "n": "x"}, None, {"id": "c"}]
    assert read(edit(path, text, "items", None, new)) == [new[0], new[2]]
    assert read(edit(path, text, "items", None, [None, None, None])) == []


def test_edit_toml_keeps_comments() -> None:
    first = '# top\n\n[[t]] # one\nid = "a # b" # note\ntags = [\n  "x",\n  "y",\n]\n'
    text = first + '\n# two\n[[t]]\nid = "c"\n'
    old = [raw for *_, raw in parse(Path("a.toml"), text, "t", None)]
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
    monkeypatch.setattr("fiche.__main__.load_stores", lambda path, chosen: {"store": store})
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
        # The mistake is the point
        # ty: ignore[invalid-argument-type]
        Ref("projects", on_delete="casade")


class TestFilesNamedAfterARecord:
    def test_a_pattern_for_new_records_names_the_file(self, tmp_path: Path) -> None:
        pages = Store(tmp_path)

        @pages.collection("**/*.toml", name="pages", new_records="{folder}/page-{id}.toml")
        class Page(BaseModel):
            id: Annotated[str, Key()]
            folder: str

        (tmp_path / "x").mkdir()
        (tmp_path / "x" / "page-a.toml").write_text('id = "a"\nfolder = "x"\n')
        write(plan_rename(pages, "pages", "a", "b").changes)
        assert (tmp_path / "x" / "page-b.toml").read_text() == 'id = "b"\nfolder = "x"\n'
        assert not (tmp_path / "x" / "page-a.toml").exists()

    def test_another_name_stays(self, store: Store, tmp_path: Path) -> None:
        (tmp_path / "people" / "third.toml").write_text('id = "cid"\n')
        write(plan_rename(store, "people", "cid", "cy").changes)
        assert (tmp_path / "people" / "third.toml").read_text() == 'id = "cy"\n'

    def test_a_name_that_is_taken_is_refused(self, store: Store, tmp_path: Path) -> None:
        (tmp_path / "people" / "cid.toml").write_text('id = "dee"\n')
        with pytest.raises(MoveError, match=r"cid\.toml already exists"):
            plan_rename(store, "people", "bob", "cid")


class TestDataThatIsTooHardToChange:
    @pytest.mark.parametrize(
        ("kind", "raw"),
        [
            pytest.param(list[str], "a b", id="a list written as one text"),
            pytest.param(dict[str, list[str]], "a b", id="a table written as one text"),
            pytest.param(list[str], "[A, B]", id="items written in another way"),
        ],
    )
    def test_nothing_happens_if_a_link_is_not_written_as_expected(
        self, tmp_path: Path, kind: Any, raw: str
    ) -> None:
        def read(value: Any) -> Any:
            words = value.split() if isinstance(value, str) else [v.lower() for v in value]
            return words if kind == list[str] else {"all": words}

        linked: Any = (
            Annotated[list[str], Ref("tags")]
            if kind == list[str]
            else dict[str, Annotated[list[str], Ref("tags")]]
        )

        store = Store(tmp_path)

        @store.collection("tags.yaml")
        class Tag(BaseModel):
            id: Annotated[str, Key()]

        @store.collection("items.yaml")
        class Item(BaseModel):
            tags: Annotated[linked, BeforeValidator(read)]

        (tmp_path / "tags.yaml").write_text("- id: a\n- id: b\n")
        (tmp_path / "items.yaml").write_text(f"- tags: {raw}\n")
        with pytest.raises(MoveError, match="nothing was changed"):
            plan_rename(store, "tags", "a", "c")

    def test_a_file_with_something_else_is_not_removed(self, tmp_path: Path) -> None:
        (tmp_path / "me.yaml").write_text("version: 1\nperson:\n  id: ann\n")
        people = Collection(Person, "me.yaml", root=tmp_path, key="id", at="person")
        with pytest.raises(MoveError, match="also holds version"):
            plan_delete(Store(people=people), "people", ["ann"])

    def test_a_format_that_can_not_be_edited_is_named(self, tmp_path: Path) -> None:
        (tmp_path / "people.jsonc").write_text('[{"id": "ann"}] // all\n')
        people = Collection(Person, "people.jsonc", root=tmp_path, key="id")
        with pytest.raises(MoveError, match="can't be changed automatically: JSON with comments"):
            plan_delete(Store(people=people), "people", ["ann"])


def test_a_date_as_a_key_stays_a_date(tmp_path: Path) -> None:
    class Day(BaseModel):
        day: date

    (tmp_path / "days.yaml").write_text("- day: 2026-01-02\n")
    days = Collection(Day, "days.yaml", root=tmp_path, key="day")
    write(plan_rename(Store(days=days), "days", "2026-01-02", "2026-01-03").changes)
    assert (tmp_path / "days.yaml").read_text() == "- day: 2026-01-03\n"


def test_records_without_a_key_can_not_be_found(tmp_path: Path) -> None:
    (tmp_path / "people.yaml").write_text("- id: ann\n")
    store = Store(people=Collection(Person, "people.yaml", root=tmp_path))
    with pytest.raises(MoveError, match="people has no key"):
        plan_delete(store, "people", ["ann"])


class TestProblemsThatWereThereBefore:
    """A change doesn't have to solve them, but must not add another one."""

    @pytest.fixture
    def broken(self, store: Store, tmp_path: Path) -> Store:
        (tmp_path / "tasks.csv").write_text("id,project\n1,gone\n")
        return store

    def test_the_same_mistake_again_is_a_new_problem(self, broken: Store) -> None:
        with pytest.raises(
            MoveError, match=r"nothing was added:\n.*line 3: project: 'gone' is not in"
        ):
            add(broken, "tasks", {"id": 2, "project": "gone"}, None, ask=False)

    def test_another_record_can_still_be_added(self, broken: Store, tmp_path: Path) -> None:
        write(add(broken, "tasks", {"id": 2, "project": "new"}, None, ask=False).changes)
        assert (tmp_path / "tasks.csv").read_text() == "id,project\n1,gone\n2,new\n"

    def test_one_can_get_another_place_in_a_list(self, store: Store, tmp_path: Path) -> None:
        file = tmp_path / "projects.yaml"
        file.write_text("- id: old\n  skills: [git, gone]\n- id: new\n")
        write(plan_delete(store, "skills", ["git"]).changes)
        assert file.read_text() == "- id: old\n  skills: [gone]\n- id: new\n"

    def test_a_file_with_one_can_get_another_name(self, store: Store, tmp_path: Path) -> None:
        """The problem moves along with the record."""
        folder = tmp_path / "projects"
        folder.mkdir()
        (folder / "site.yaml").write_text("id: site\nparent: gone\n")
        projects = Collection(Project, "projects/*.yaml", root=tmp_path, key="id")
        store = Store(projects=projects, skills=store.collections["skills"])
        write(plan_rename(store, "projects", "site", "page").changes)
        assert (folder / "page.yaml").read_text() == "id: page\nparent: gone\n"


def test_a_record_can_be_deleted_for_two_reasons(store: Store, tmp_path: Path) -> None:
    """Both of these tasks go with a project, and one of them was also chosen."""
    write(plan_delete(store, "projects", ["old", "new", "old"]).changes)
    assert (tmp_path / "tasks.csv").read_text() == "id,project,reviewer\n"
