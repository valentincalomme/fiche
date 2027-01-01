"""How `fiche set` changes one record, and when it refuses to."""

from pathlib import Path
from typing import Annotated, Any

import pytest

from fiche import Headings, Key, Record, Ref, Store, slug
from fiche.__main__ import main
from fiche._links import plan_set
from fiche._move import MoveError

MODELS = """
from pathlib import Path
from typing import Annotated, Literal
from fiche import Key, Record, Ref, Store, slug

store = Store(Path(__file__).parent)

@store.collection("skills.yaml", must_be_referenced=True)
class Skill(Record):
    id: Annotated[str, Key()]

@store.collection("projects.yaml", sort="name")
class Project(Record):
    id: Annotated[str, Key(slug("name"))]
    name: str
    status: Literal["active", "finished"] = "active"
    skills: Annotated[list[str], Ref(Skill)] = []
"""
PROJECTS = """\
# My projects

- id: site # short
  name: Site
  status: active # for now
  skills: [python]
- id: tool
  name: Tool
  skills:
    - git
"""


@pytest.fixture
def projects(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    (tmp_path / "models.py").write_text(MODELS)
    (tmp_path / "pyproject.toml").write_text('[tool.fiche]\nstore = "models.py"\n')
    (tmp_path / "skills.yaml").write_text("- id: python\n- id: git\n")
    (tmp_path / "projects.yaml").write_text(PROJECTS)
    monkeypatch.chdir(tmp_path)
    return tmp_path / "projects.yaml"


class TestCommand:
    def test_changes_only_what_you_name(
        self, projects: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert main(["set", "projects", "site", "status=finished", "skills=python,git"]) == 0
        assert capsys.readouterr().out == "changed projects.yaml\n"
        assert projects.read_text(encoding="utf-8") == PROJECTS.replace(
            "status: active", "status: finished"
        ).replace("[python]", "[python, git]")
        assert main(["check"]) == 0

    def test_can_change_add_and_remove_fields_at_once(self, projects: Path) -> None:
        assert main(["set", "projects", "tool", "name=Kit", "status=finished", "skills="]) == 0
        (kit,) = [
            r for r in projects.read_text(encoding="utf-8").split("- id: ") if r.startswith("tool")
        ]
        assert kit == "tool\n  name: Kit\n  status: finished\n"

    def test_keeps_the_file_sorted(self, projects: Path) -> None:
        assert main(["set", "projects", "site", "name=Website"]) == 0
        assert projects.read_text(encoding="utf-8").index("tool") < projects.read_text(
            encoding="utf-8"
        ).index("Website")

    def test_a_dry_run_only_shows_it(
        self, projects: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert main(["set", "projects", "site", "--dry-run", "status=finished"]) == 0
        assert "+  status: finished # for now" in capsys.readouterr().out
        assert projects.read_text(encoding="utf-8") == PROJECTS

    def test_doing_it_twice_changes_nothing(
        self, projects: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert main(["set", "projects", "site", "status=active"]) == 0
        assert capsys.readouterr().out == "nothing to change\n"
        assert projects.read_text(encoding="utf-8") == PROJECTS

    @pytest.mark.usefixtures("projects")
    def test_says_which_record_is_no_longer_used(self, capsys: pytest.CaptureFixture[str]) -> None:
        assert main(["set", "projects", "tool", "skills=python"]) == 0
        assert "after this, id: 'git' is not used by any record\n" in capsys.readouterr().out

    @pytest.mark.parametrize(
        ("arguments", "message"),
        [
            pytest.param(["site", "status=done"], "should be 'active' or", id="another value"),
            pytest.param(["site", "name="], "name: Field required", id="without a required field"),
            pytest.param(["site", "skills=rust"], "'rust' is not in skills", id="a broken link"),
            pytest.param(["site", "id=page"], "fiche rename projects site NEW", id="the key"),
            pytest.param(["site", "stars=3"], "no field 'stars'", id="an unknown field"),
            pytest.param(["site", "stars="], "no field 'stars'", id="removing an unknown field"),
            pytest.param(["site", "status"], "look like field=value", id="no equals sign"),
            pytest.param(["page", "status=active"], "no record 'page'", id="an unknown record"),
        ],
    )
    def test_refuses_and_writes_nothing(
        self,
        projects: Path,
        arguments: list[str],
        message: str,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        assert main(["set", "projects", *arguments]) == 1
        assert message in capsys.readouterr().err
        assert projects.read_text(encoding="utf-8") == PROJECTS

    def test_can_repair_an_invalid_record(self, projects: Path) -> None:
        projects.write_text(PROJECTS.replace("active", "actve"), encoding="utf-8")
        assert main(["set", "projects", "site", "status=active"]) == 0
        assert projects.read_text(encoding="utf-8") == PROJECTS

    def test_an_id_has_to_be_in_the_file(
        self, projects: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        projects.write_text("- name: Site\n", encoding="utf-8")
        assert main(["set", "projects", "site", "status=active"]) == 1
        assert "add it with `fiche check --fix`" in capsys.readouterr().err

    def test_an_earlier_problem_elsewhere_does_not_matter(self, projects: Path) -> None:
        projects.write_text(PROJECTS.replace("- git", "- rust"), encoding="utf-8")
        assert main(["set", "projects", "site", "status=finished"]) == 0
        assert "- rust" in projects.read_text(encoding="utf-8")


class Item(Record):
    id: Annotated[str, Key()]
    title: str
    stars: int = 0
    parent: Annotated[str, Ref("items")] | None = None


@pytest.mark.parametrize(
    ("name", "before", "after"),
    [
        (
            "items.yaml",
            "- id: a\n  title: A # t\n  parent: a\n",
            "- id: a\n  title: B # t\n  stars: 5\n",
        ),
        (
            "items.json",
            '[{"id": "a", "title": "A", "parent": "a"}]',
            '[{"id": "a", "title": "B", "stars": 5}]',
        ),
        (
            "items.jsonl",
            '{"id": "a", "title": "A", "parent": "a"}\n',
            '{"id": "a", "title": "B", "stars": 5}\n',
        ),
        ("items.csv", "id,title,parent\na,A,a\n", "id,title,parent,stars\na,B,,5\n"),
        ("items.tsv", "id\ttitle\tparent\na\tA\ta\n", "id\ttitle\tparent\tstars\na\tB\t\t5\n"),
        (
            "items.toml",
            'id = "a"\ntitle = "A" # t\nparent = "a"\n',
            'stars = 5\nid = "a"\ntitle = "B" # t\n',
        ),
        (
            "items.md",
            "---\nid: a\ntitle: A # t\nparent: a\n---\nText\n",
            "---\nid: a\ntitle: B # t\nstars: 5\n---\nText\n",
        ),
    ],
)
def test_every_format_that_can_be_edited(
    tmp_path: Path, name: str, before: str, after: str
) -> None:
    # Windows would write other line endings, and fiche keeps those
    (tmp_path / name).write_text(before, newline="\n")
    store = Store(tmp_path)
    store.add(Item, name)
    (change,) = plan_set(store, "items", "a", {"title": "B", "stars": "5"}, ["parent"]).changes
    assert change.new == after


def items(folder: Path, text: str, **settings: Any) -> Store:
    """A store with one file for each record, named after its title."""
    store = Store(folder)
    store.add(Item, "items/*.yaml", **settings)
    (folder / "items").mkdir()
    (folder / "items" / "A.yaml").write_text(text, newline="\n")
    return store


class TestFiles:
    def test_move_when_they_are_named_after_the_field(self, tmp_path: Path) -> None:
        store = items(tmp_path, "id: a\ntitle: A\n", new_records="items/{title}.yaml")
        changes = plan_set(store, "items", "a", {"title": "B"}).changes
        assert [(c.path.name, c.new) for c in changes] == [
            ("A.yaml", None),
            ("B.yaml", "id: a\ntitle: B\n"),
        ]

    def test_do_not_replace_another(self, tmp_path: Path) -> None:
        store = items(tmp_path, "id: a\ntitle: A\n", new_records="items/{title}.yaml")
        (tmp_path / "items" / "B.yaml").write_text("id: b\ntitle: B\n")
        with pytest.raises(MoveError, match=r"items/B\.yaml already exists"):
            plan_set(store, "items", "a", {"title": "B"})

    def test_stay_when_they_are_named_after_the_key(self, tmp_path: Path) -> None:
        store = items(tmp_path, "id: A\ntitle: A\n")
        (change,) = plan_set(store, "items", "A", {"title": "B"}).changes
        assert change.path.name == "A.yaml"

    def test_get_the_default_of_a_removed_field_if_defaults_are_written(
        self, tmp_path: Path
    ) -> None:
        store = items(tmp_path, "id: a\ntitle: A\nstars: 5\n", populate_defaults=True)
        (change,) = plan_set(store, "items", "a", {}, ["stars"]).changes
        assert change.new == "id: a\ntitle: A\nstars: 0\n"

    def test_that_are_too_hard_to_edit_are_left_alone(self, tmp_path: Path) -> None:
        store = items(tmp_path, "id: a\ntitle: &t A\n")
        with pytest.raises(MoveError, match="can't be changed automatically"):
            plan_set(store, "items", "a", {"title": "B"})


class TestTheTextOfAMarkdownFile:
    @pytest.fixture
    def store(self, tmp_path: Path) -> Store:
        class Note(Record):
            id: Annotated[str, Key(slug("content"))]
            title: str = ""
            content: Annotated[str, Headings("*", "## Result")]

        store = Store(tmp_path)
        store.add(Note, "*.md", name="notes", body="content")
        return store

    @pytest.mark.parametrize(
        ("old", "new"),
        [
            pytest.param(
                "---\nid: a # short\n---\n## Result\nOld\n",
                "---\nid: a # short\n---\n## Result\nNew\n",
                id="only the text changes",
            ),
            pytest.param(
                "---\r\nid: a\r\n---\r\n\r\n## Result\r\n",
                "---\r\nid: a\r\n---\r\n## Result\r\nNew\r\n",
                id="line endings of Windows stay",
            ),
            pytest.param(
                "---\nid: a\n---", "---\nid: a\n---\n## Result\nNew\n", id="there was no text yet"
            ),
        ],
    )
    def test_is_replaced(self, store: Store, tmp_path: Path, old: str, new: str) -> None:
        (tmp_path / "a.md").write_bytes(old.encode())
        (change,) = plan_set(store, "notes", "a", {"content": "## Result\nNew\n"}).changes
        assert change.new == new

    def test_can_change_together_with_the_fields_above_it(
        self, store: Store, tmp_path: Path
    ) -> None:
        (tmp_path / "a.md").write_text("---\nid: a\n---\n## Result\n", newline="\n")
        values = {"content": "Hi\n## Result\n", "title": "A"}
        (change,) = plan_set(store, "notes", "a", values).changes
        assert change.new == "---\nid: a\ntitle: A\n---\nHi\n## Result\n"

    def test_has_to_keep_the_headings(self, store: Store, tmp_path: Path) -> None:
        (tmp_path / "a.md").write_text("---\nid: a\n---\n## Result\n", newline="\n")
        with pytest.raises(MoveError, match="'## Result' is missing"):
            plan_set(store, "notes", "a", {"content": "New\n"})

    def test_can_be_emptied(self, tmp_path: Path) -> None:
        class Note(Record):
            id: Annotated[str, Key()]
            content: str

        (tmp_path / "a.md").write_text("---\nid: a\n---\nText\n", newline="\n")
        store = Store(tmp_path)
        store.add(Note, "*.md", name="notes", body="content")
        (change,) = plan_set(store, "notes", "a", {}, ["content"]).changes
        assert change.new == "---\nid: a\n---\n"

    def test_typed_in_a_terminal_ends_with_a_new_line(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.chdir(tmp_path)
        (tmp_path / "models.py").write_text(
            "from typing import Annotated\n"
            "from fiche import Key, Record, Store\n"
            "store = Store()\n"
            "@store.collection('*.md', name='notes', body='content')\n"
            "class Note(Record):\n"
            "    id: Annotated[str, Key()]\n"
            "    content: str\n"
        )
        (tmp_path / "a.md").write_text("---\nid: a\n---\nText\n", newline="\n")
        assert main(["set", "--store", "models.py", "notes", "a", "content=[New]"]) == 0
        assert (tmp_path / "a.md").read_text() == "---\nid: a\n---\n[New]\n"
