import itertools
import sys
from datetime import date
from pathlib import Path
from typing import Annotated, Any

import pytest
from pydantic import BaseModel

from answers import answer
from fiche import Collection, Key, Ref, Store, content_hash
from fiche.__main__ import main
from fiche._files import append, dump, has_comments, parse
from fiche._fix import write
from fiche._formats._base import FORMATS
from fiche._move import MoveError, plan_convert, plan_import
from fiche._paths import matches
from fiche._wizard import add


class Item(BaseModel, extra="forbid"):
    id: str
    name: str
    size: int = 1
    ratio: float | None = None
    done: bool = False
    day: date | None = None


ITEMS: list[dict[str, Any]] = [
    {"id": "a", "name": 'Quote " and, comma', "size": 3, "ratio": 0.5, "day": date(2024, 1, 2)},
    {"id": "b", "name": "true", "done": True},
    {"id": "c", "name": "# é: 'x'\n\nlast\n", "size": 0},
    {"id": "d", "name": "007"},
]
LISTS = [".yaml", ".toml", ".json", ".jsonc", ".jsonl", ".csv", ".tsv"]


def items(root: Path, pattern: str, **settings: Any) -> Collection[Item]:
    return Collection(Item, pattern, root=root, key="id", at="items", **settings)


@pytest.mark.parametrize(("start", "end"), list(itertools.permutations(LISTS, 2)))
def test_convert_keeps_every_value(tmp_path: Path, start: str, end: str) -> None:
    text = dump(Path(f"x{start}"), ITEMS, "items", None, many=True)
    (tmp_path / f"x{start}").write_text(text, encoding="utf-8")
    before = items(tmp_path, f"*{start}")
    expected = [Item(**i) for i in ITEMS]
    assert list(before.load()) == expected

    conversion = plan_convert(Store(items=before), "items", to=end)
    assert conversion.new_pattern == f"*{end}"
    write(conversion.changes)
    assert [p.name for p in tmp_path.iterdir()] == [f"x{end}"]
    assert list(items(tmp_path, f"*{end}").load()) == expected


@pytest.mark.parametrize("suffix", [s for s in FORMATS if s not in (*LISTS[4:], ".txt")])
def test_convert_to_a_file_each_and_back(tmp_path: Path, suffix: str) -> None:
    text = dump(Path("all.yaml"), ITEMS, None, None, many=True)
    (tmp_path / "all.yaml").write_text(text, encoding="utf-8")
    whole = Collection(Item, "all.yaml", root=tmp_path, key="id")
    conversion = plan_convert(Store(items=whole), "items", into=f"each/{{id}}{suffix}")
    write(conversion.changes)
    assert not (tmp_path / "all.yaml").exists()
    each = Collection(Item, conversion.new_pattern or "", root=tmp_path, key="id")
    assert len(each.load()) == 4

    write(plan_convert(Store(items=each), "items", into="all.yaml").changes)
    assert list(whole.load()) == [Item(**i) for i in ITEMS]


def test_convert_refuses_to_lose_anything(tmp_path: Path) -> None:
    file = tmp_path / "x.yaml"
    file.write_text("# keep\nitems:\n- {id: a, name: A}\n")
    store = Store(items=items(tmp_path, "*.yaml"))
    with pytest.raises(MoveError, match="comments"):
        plan_convert(store, "items", to="json")
    assert plan_convert(store, "items", to="json", drop_comments=True).records == 1
    (tmp_path / "x.json").write_text("{}")
    with pytest.raises(MoveError, match="already exists"):
        plan_convert(store, "items", to="json", drop_comments=True)
    file.write_text("title: Mine\nitems:\n- {id: a, name: A}\n")
    with pytest.raises(MoveError, match="also holds title"):
        plan_convert(store, "items", to="toml")


def test_convert_refuses_unsafe_file_names(tmp_path: Path) -> None:
    (tmp_path / "x.yaml").write_text("- {id: ../../a, name: A}\n")
    store = Store(items=Collection(Item, "x.yaml", root=tmp_path, key="id"))
    with pytest.raises(MoveError, match="can't be used in a file name"):
        plan_convert(store, "items", into="{id}.yaml")


@pytest.mark.parametrize(
    ("name", "text", "expected"),
    [
        ("a.yaml", "a: 'x # y'\n", False),
        ("a.yaml", "a: x#y\n", False),
        ("a.yaml", "a: x # y\n", True),
        ("a.yaml", "a: 1\n# end\n", True),
        ("a.yaml", "a: |\n  # text\nb: 1\n", False),
        ("a.toml", 'a = "x # y"\n', False),
        ("a.toml", "a = 1 # y\n", True),
        ("a.jsonc", '{"a": "https://x"}', False),
        ("a.jsonc", '{"a": 1} // x', True),
        ("a.md", "---\na: 1\n---\n# Title\n", False),
        ("a.md", "---\na: 1 # x\n---\n", True),
    ],
)
def test_has_comments(name: str, text: str, expected: bool) -> None:
    assert has_comments(Path(name), text) is expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("", "- id: z\n"),
        ("[]\n", "- id: z\n"),
        ("# top\n", "# top\n- id: z\n"),
        ("---\n# top\n", "---\n# top\n- id: z\n"),
        ("null # none yet\n", "- id: z\n# none yet\n"),
        ("# top\n[]\n", "# top\n- id: z\n"),
        ("- id: a", "- id: a\n- id: z\n"),
        ("- id: a\n\n- id: b\n# end\n", "- id: a\n\n- id: b\n\n- id: z\n# end\n"),
        ("- id: a\r\n", "- id: a\r\n- id: z\r\n"),
    ],
)
def test_append_to_yaml(text: str, expected: str) -> None:
    assert append(Path("a.yaml"), text, None, [{"id": "z"}]) == expected


@pytest.mark.parametrize("suffix", LISTS)
def test_append_to_every_format(suffix: str) -> None:
    path = Path(f"a{suffix}")
    text = append(path, dump(path, ITEMS[:1], "items", None, many=True), "items", ITEMS[1:])
    found = [Item.model_validate(raw) for *_, raw in parse(path, text, "items", None)]
    assert found == [Item(**i) for i in ITEMS]


def test_append_new_csv_column() -> None:
    text = append(Path("a.csv"), "id,name\na,A\n", None, [{"id": "b", "name": "B", "size": 2}])
    assert text == "id,name,size\na,A,\nb,B,2\n"


def test_matches_as_glob_does(tmp_path: Path) -> None:
    files = ["a.yaml", "b.yml", "d/a.yaml", "d/e/a.yaml", "d/ab.yaml"]
    for file in files:
        (tmp_path / file).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / file).touch()
    for pattern in ("*.yaml", "**/*.yaml", "d/**/*.yaml", "d/?.yaml", "*/[ab].yaml", "d/[!b]*.y*"):
        found = {p.relative_to(tmp_path).as_posix() for p in tmp_path.glob(pattern) if p.is_file()}
        assert {f for f in files if matches(pattern, f)} == found, pattern


def test_import(tmp_path: Path) -> None:
    class Link(BaseModel):
        id: str
        url: str
        stars: int = 0

    links = Collection(Link, "l.yaml", root=tmp_path, key="id", generate=content_hash("url"))
    store = Store(links=links)
    source = tmp_path / "in.csv"
    source.write_text("Address,stars,junk\nhttps://a,3,x\nhttps://b,,x\n")
    addition = plan_import(store, "links", source, names={"Address": "url"})
    assert addition.ignored == ("junk",)
    write(addition.changes)
    assert [(link.url, link.stars) for link in links.load()] == [("https://a", 3), ("https://b", 0)]
    assert "stars: 3\n" in (tmp_path / "l.yaml").read_text()

    with pytest.raises(MoveError, match=r"already used in .*l.yaml"):
        plan_import(store, "links", source, names={"Address": "url"})
    again = plan_import(store, "links", source, names={"Address": "url"}, skip_duplicates=True)
    assert (again.skipped, again.changes) == (2, [])


def test_import_refuses_broken_links(tmp_path: Path) -> None:
    class Task(BaseModel):
        id: str
        item: Annotated[str, Ref("items")]

    (tmp_path / "i.yaml").write_text("- {id: a, name: A}\n")
    (tmp_path / "in.json").write_text('[{"id": "t", "item": "nope"}]')
    store = Store(
        items=Collection(Item, "i.yaml", root=tmp_path, key="id"),
        tasks=Collection(Task, "t.yaml", root=tmp_path, key="id"),
    )
    with pytest.raises(MoveError, match="'nope' is not in items"):
        plan_import(store, "tasks", tmp_path / "in.json")


STORE = """
from pathlib import Path
from typing import Annotated, Literal
from pydantic import BaseModel, Field
from fiche import Collection, Headings, Ref, Store, slug

class Skill(BaseModel, extra="forbid"):
    id: str

class Project(BaseModel, extra="forbid"):
    id: str
    name: str = Field(min_length=2)
    status: Literal["planned", "active"]
    stars: int = 0
    skills: Annotated[list[str], Ref("skills")] = []

class Note(BaseModel, extra="forbid"):
    title: str
    text: Annotated[str, Headings("# *", "## Result")]

root = Path(__file__).parent
store = Store(
    skills=Collection(Skill, "skills.yaml", root=root, key="id"),
    projects=Collection(Project, "projects/*.yaml", root=root, key="id", generate=slug("name"),
                        new_records="projects/{id}.yaml"),
    notes=Collection(Note, "notes/*.md", root=root, body="text"),
)
"""


@pytest.fixture
def site(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    (tmp_path / "models.py").write_text(STORE)
    (tmp_path / "skills.yaml").write_text("- id: python\n- id: git\n")
    (tmp_path / "pyproject.toml").write_text('[tool.fiche]\nstore = "models.py"\n')
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_add_from_arguments(site: Path) -> None:
    assert main(["add", "projects", "name=My site", "status=active", "skills=git, python"]) == 0
    assert (site / "projects" / "my-site.yaml").read_text() == (
        "id: my-site\nname: My site\nstatus: active\nskills: [git, python]\n"
    )


def test_add_without_asking_reports_what_is_missing(
    site: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["add", "projects", "name=My site", "--no-input"]) == 1
    assert "status: Field required" in capsys.readouterr().err
    assert main(["add", "projects", "nam=My site"]) == 1
    assert "no field 'nam'" in capsys.readouterr().err
    assert not (site / "projects").exists()


def test_add_asks_again_until_an_answer_fits(
    site: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    left = answer(monkeypatch, "", "", "x", "Site", "3", "2", "many", "4", "3", "1", "y")
    assert main(["add", "projects"]) == 0, capsys.readouterr()
    assert not left
    assert (site / "projects" / "site.yaml").read_text() == (
        "id: site\nname: Site\nstatus: active\nstars: 4\nskills: [python]\n"
    )
    output = capsys.readouterr().out
    assert "1) planned  2) active" in output
    assert "3 is not in skills" in output


def test_add_can_be_cancelled(site: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    answer(monkeypatch, "", "Site", "1", "", "", "n")
    assert main(["add", "projects"]) == 1
    answer(monkeypatch, "", "Site")
    assert main(["add", "projects"]) == 1
    assert not (site / "projects").exists()


def test_add_asks_again_after_a_duplicate(site: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    left = answer(monkeypatch, "git", "rust", "")
    assert main(["add", "skills"]) == 0
    assert not left
    assert (site / "skills.yaml").read_text() == "- id: python\n- id: git\n- id: rust\n"


def test_add_markdown_in_an_editor(site: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    script = site / "edit.py"
    script.write_text(
        "import sys; p = sys.argv[1]; t = open(p).read()\n"
        "open(p, 'w').write(t.replace('# \\n', '# Hello\\n', 1) + 'It works.\\n')\n"
    )
    monkeypatch.setenv("VISUAL", f"{sys.executable} {script}")
    left = answer(monkeypatch, "wrong.txt", "notes/hello.md", "Hello", "", "")
    assert main(["add", "notes"]) == 0
    assert not left
    assert (site / "notes" / "hello.md").read_text() == (
        "---\ntitle: Hello\n---\n# Hello\n\n## Result\nIt works.\n"
    )


def test_new_records_must_fit_the_pattern(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="doesn't fit"):
        Collection(Item, "items/*.yaml", root=tmp_path, new_records="other/{id}.yaml")


def test_the_wizard_names_the_collection_of_a_linked_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    store = Store(tmp_path)

    @store.collection("skills.yaml")
    class Skill(BaseModel):
        id: Annotated[str, Key()]

    @store.collection("tasks.yaml")
    class Task(BaseModel):
        skill: Annotated[str, Ref(Skill)]

    (tmp_path / "skills.yaml").write_text("- id: python\n")
    answer(monkeypatch, "rust", "python")
    add(store, "tasks", {}, None, ask=True)
    assert "rust is not in skills." in capsys.readouterr().out


def test_add_shows_the_id(site: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["add", "projects", "name=My site", "status=active"]) == 0
    assert capsys.readouterr().out == "added my-site to projects/my-site.yaml\n"
    assert main(["add", "skills", "id=rust"]) == 0
    assert capsys.readouterr().out == "added rust to skills.yaml\n"
    assert main(["add", "notes", "title=Hi", "text=# Hi\n\n## Result", "--file", "notes/a.md"]) == 0
    assert capsys.readouterr().out == "added notes/a.md\n"


class TestRefusedConversions:
    @pytest.mark.parametrize(
        ("files", "target", "message"),
        [
            pytest.param(["a.yaml"], {"to": "xml"}, "unknown format 'xml'", id="unknown format"),
            pytest.param(["a.yaml", "a.yml"], {"to": "json"}, "several files", id="same name"),
            pytest.param(
                ["a.yaml", "b.yaml"], {"into": "{size}.yaml"}, "would go to", id="same file"
            ),
            pytest.param(["a.yaml"], {"to": "yaml"}, "already stored that way", id="nothing to do"),
        ],
    )
    def test_name_the_reason(
        self, tmp_path: Path, files: list[str], target: Any, message: str
    ) -> None:
        for number, name in enumerate(files):
            (tmp_path / name).write_text(f"id: x{number}\nname: X\n")
        store = Store(items=Collection(Item, "*.y*ml", root=tmp_path, key="id"))
        with pytest.raises(MoveError, match=message):
            plan_convert(store, "items", **target)

    def test_a_value_that_the_format_can_not_hold(self, tmp_path: Path) -> None:
        class Note(BaseModel):
            text: str | None = None

        # In CSV, an empty text and no text look the same.
        (tmp_path / "a.yaml").write_text('- text: ""\n')
        store = Store(notes=Collection(Note, "*.yaml", root=tmp_path))
        with pytest.raises(MoveError, match="would not hold the same data"):
            plan_convert(store, "notes", to="csv")


class TestRefusedImports:
    def run(self, folder: Path, records: str, **settings: Any) -> None:
        (folder / "new.json").write_text(records)
        file = settings.pop("file", None)
        store = Store(items=Collection(Item, root=folder, key="id", **settings))
        plan_import(store, "items", folder / "new.json", file=file)

    def test_something_that_is_not_a_record(self, tmp_path: Path) -> None:
        with pytest.raises(MoveError, match="valid dictionary"):
            self.run(tmp_path, "[1]", pattern="a.yaml")

    def test_two_records_for_one_file(self, tmp_path: Path) -> None:
        records = '[{"id": "a", "name": "A"}, {"id": "b", "name": "B"}]'
        with pytest.raises(MoveError, match="more than one record"):
            self.run(tmp_path, records, pattern="*.yaml", new_records="{size}.yaml")

    def test_no_file_to_choose(self, tmp_path: Path) -> None:
        with pytest.raises(MoveError, match="say which file new records go to"):
            self.run(tmp_path, '[{"id": "a", "name": "A"}]', pattern="*.yaml")

    def test_a_file_outside_the_pattern(self, tmp_path: Path) -> None:
        with pytest.raises(MoveError, match="doesn't fit the pattern"):
            self.run(tmp_path, '[{"id": "a", "name": "A"}]', pattern="*.yaml", file="a.json")

    def test_a_list_in_csv(self, tmp_path: Path) -> None:
        (tmp_path / "new.json").write_text('[{"tags": ["a"]}]')

        class Tagged(BaseModel):
            tags: list[str]

        store = Store(items=Collection(Tagged, "a.csv", root=tmp_path))
        with pytest.raises(MoveError, match="can't hold a list"):
            plan_import(store, "items", tmp_path / "new.json")
