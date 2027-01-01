import json
import runpy
from pathlib import Path

import pytest
from pydantic import BaseModel

from fiche import Collection, CollectionError, Store
from fiche._fix import write as write_changes
from fiche._move import MoveError, plan_convert, plan_import
from fiche._wizard import add


class Item(BaseModel, extra="forbid"):
    id: str
    size: int = 1


def write(root: Path, **files: str) -> None:
    for name, text in files.items():
        stem, suffix = name.rsplit("_", 1)
        (root / f"{stem}.{suffix}").write_text(text, encoding="utf-8")


@pytest.mark.parametrize(
    ("suffix", "text"),
    [
        ("csv", "id,size\na,2\nb,\n"),
        ("csv", "\ufeffid,size\na,2\nb,\n"),
        ("json", '[{"id": "a", "size": 2}, {"id": "b"}]'),
        ("tsv", "id\tsize\na\t2\nb\t\n"),
        ("jsonc", '[ // one\n {"id": "a", "size": 2,}, /* , */ {"id": "b"},\n]'),
        ("jsonl", '{"id": "a", "size": 2}\n\n{"id": "b"}\n'),
        ("yaml", "- {id: a, size: 2}\n- {id: b}\n"),
        ("yml", "- {id: a, size: 2}\n- {id: b}\n"),
    ],
)
def test_formats(tmp_path: Path, suffix: str, text: str) -> None:
    write(tmp_path, **{f"x_{suffix}": text})
    assert Collection(Item, f"*.{suffix}", root=tmp_path).load() == [
        Item(id="a", size=2),
        Item(id="b"),
    ]


def test_toml_records_under_a_key(tmp_path: Path) -> None:
    write(tmp_path, x_toml='[[item]]\nid = "a"\n[[item]]\nid = "b"\n')
    records = Collection(Item, "*.toml", root=tmp_path, at="item").load()
    assert [r.id for r in records] == ["a", "b"]


def test_one_record_per_file_in_nested_folders(tmp_path: Path) -> None:
    (tmp_path / "n" / "m").mkdir(parents=True)
    (tmp_path / "top.yaml").write_text("id: top")
    (tmp_path / "n" / "m" / "deep.yaml").write_text("id: deep")
    records = Collection(Item, "**/*.yaml", root=tmp_path).load()
    assert {r.id for r in records} == {"top", "deep"}


def test_every_problem_is_reported_with_its_place(tmp_path: Path) -> None:
    write(tmp_path, a_csv="id,size\na,big\n,3\n", b_yaml="- {id: x, sise: 3}\n", c_json="{oops")
    with pytest.raises(CollectionError) as caught:
        Collection(Item, "*", root=tmp_path).load()
    found = [(p.path.name, p.where, p.message.split(":")[0]) for p in caught.value.problems]
    assert found[:3] == [
        ("a.csv", "line 2", "size"),
        ("a.csv", "line 3", "id"),
        ("b.yaml", "record 1", "sise"),
    ]
    assert found[3][0] == "c.json"
    assert len(found) == 4


def test_a_source_and_a_problem_have_the_line_apart(tmp_path: Path) -> None:
    write(tmp_path, a_yaml="# Mine\n- id: x\n\n- id: y\n  size: big\n")
    collection = Collection(Item, "*.yaml", root=tmp_path)
    (problem,) = collection.check()
    assert (problem.where, problem.line) == ("record 2", 4)
    assert "a.yaml: record 2 (line 4): size: " in str(problem)
    write(tmp_path, a_yaml="# Mine\n- id: x\n")
    records = collection.load()
    source = records.source(records[0])
    assert (source.position, source.line) == ("record 1", 2)


def test_duplicate_keys_across_files(tmp_path: Path) -> None:
    write(tmp_path, a_yaml="id: same", b_yaml="id: same")
    (problem,) = Collection(Item, "*.yaml", root=tmp_path, key="id").check()
    assert problem.path.name == "b.yaml"
    assert "a.yaml" in problem.message


@pytest.mark.parametrize(
    ("text", "at"),
    [
        pytest.param("", None, id="empty"),
        pytest.param("# - id: a\n", None, id="only comments"),
        pytest.param("", "items", id="empty, with at"),
        pytest.param("other: 1\nitems:\n  # - id: a\n", "items", id="only comments in at"),
    ],
)
def test_a_yaml_file_can_wait_for_its_first_record(
    tmp_path: Path, text: str, at: str | None
) -> None:
    write(tmp_path, a_yaml=text)
    items = Collection(Item, "a.yaml", root=tmp_path, at=at, key="id")
    assert items.check() == []
    store = Store(items=items)
    write_changes(add(store, "items", {"id": "a"}, None, ask=False).changes)
    assert items.load() == [Item(id="a")]
    assert (tmp_path / "a.yaml").read_text().startswith(text.partition("  #")[0])
    assert text.count("#") == (tmp_path / "a.yaml").read_text().count("#")


def test_a_yaml_file_without_records_can_be_converted(tmp_path: Path) -> None:
    write(tmp_path, a_yaml="", b_yaml="- id: b\n")
    store = Store(items=Collection(Item, "*.yaml", root=tmp_path, key="id"))
    write_changes(plan_convert(store, "items", to="json").changes)
    assert (tmp_path / "a.json").read_text() == "[]\n"


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("x_yaml", "hello"),
        ("x_json", "null"),
        ("x_yaml", "a: [1"),
        ("x_toml", "= 1"),
        ("x_csv", "id,size\na,1,extra\n"),
        ("x_txt", "hello"),
        ("x_xml", "<hello/>"),
    ],
)
def test_unreadable_files_are_problems(tmp_path: Path, name: str, text: str) -> None:
    write(tmp_path, **{name: text})
    assert len(Collection(Item, "*", root=tmp_path).check()) == 1


def test_no_matching_files_is_a_problem(tmp_path: Path) -> None:
    (problem,) = Collection(Item, "nope/*.csv", root=tmp_path).check()
    assert problem.message == "no files match"


def test_queries(tmp_path: Path) -> None:
    write(tmp_path, x_csv="id,size\na,1\nb,5\nc,5\n")
    records = Collection(Item, "*.csv", root=tmp_path, key="id").load()
    assert records.get("b").size == 5
    assert [r.id for r in records.where(size=5).where(lambda r: r.id > "b")] == ["c"]
    with pytest.raises(KeyError):
        records.get("z")
    with pytest.raises(TypeError, match="colour"):
        records.where(colour="red")


def test_export(tmp_path: Path) -> None:
    write(tmp_path, x_yaml="[{id: é}, {id: b, size: 2}]")
    records = Collection(Item, "*.yaml", root=tmp_path).load()
    records.export(tmp_path / "out" / "x.json")
    records.where(id="b").export(tmp_path / "out" / "x.jsonl")
    text = (tmp_path / "out" / "x.json").read_text(encoding="utf-8")
    assert json.loads(text) == [{"id": "é", "size": 1}, {"id": "b", "size": 2}]
    assert (tmp_path / "out" / "x.jsonl").read_text() == '{"id": "b", "size": 2}\n'
    with pytest.raises(ValueError, match=r"x\.xml"):
        records.export("x.xml")


def test_example_runs(capsys: pytest.CaptureFixture[str]) -> None:
    runpy.run_path(str(Path(__file__).parents[1] / "example" / "cv.py"), run_name="__main__")
    assert capsys.readouterr().out.splitlines() == [
        "Recipe site",
        "['Photo sorter']",
        "['Data Modelling']",
        "Pydantic from python.yaml",
    ]


def test_comment_marks_inside_json_strings(tmp_path: Path) -> None:
    write(tmp_path, x_jsonc='{"id": "http://a /* b */ \\",]"}')
    (item,) = Collection(Item, "*.jsonc", root=tmp_path).load()
    assert item.id == 'http://a /* b */ ",]'


def test_text_that_is_not_utf8(tmp_path: Path) -> None:
    (tmp_path / "a.csv").write_bytes("id,size\na,1\ncafé,2\n".encode("cp1252"))
    (problem,) = Collection(Item, "*.csv", root=tmp_path).check()
    assert problem.message == "line 3 is not UTF-8 text, save the file as UTF-8"
    with pytest.raises(MoveError, match="line 3 is not UTF-8 text"):
        plan_import(Store(items=Collection(Item, "b.csv", root=tmp_path)), "items", problem.path)


@pytest.mark.parametrize(
    ("name", "text", "message"),
    [
        ("a.yaml", "- id: a\n  size: 1\n  size: 2\n", "line 3: 'size' is written twice"),
        ("a.md", "---\nid: a\nsize: 1\nsize: 2\n---\n", "line 4: 'size' is written twice"),
        ("a.json", '[{"id": "a", "size": 1, "size": 2}]', "'size' is written twice"),
        ("a.jsonc", '[{"id": "a", "size": 1, "size": 2,}]', "'size' is written twice"),
        ("a.jsonl", '{"id": "a", "size": 1, "size": 2}\n', "line 1: 'size' is written twice"),
        ("a.csv", "id,size,size\na,1,2\n", "'size' is written twice"),
    ],
)
def test_a_field_that_is_written_twice(tmp_path: Path, name: str, text: str, message: str) -> None:
    (tmp_path / name).write_text(text)
    (problem,) = Collection(Item, "*", root=tmp_path).check()
    assert problem.message == message


def test_what_is_not_written_twice(tmp_path: Path) -> None:
    write(
        tmp_path,
        a_yaml="- &a {id: a, size: 2}\n- &b {<<: *a, id: b}\n- {<<: *b, id: c, size: 3}\n",
        b_csv="id,size,,\nd,4,,\n",  # empty columns, as spreadsheets leave them
    )
    records = Collection(Item, "*", root=tmp_path).load()
    assert [(r.id, r.size) for r in records] == [("a", 2), ("b", 2), ("c", 3), ("d", 4)]


def test_a_yaml_error_shows_the_line_that_is_wrong(tmp_path: Path) -> None:
    """The fast loader of PyYAML doesn't, so a file with an error is read again by the other one."""
    write(tmp_path, a_yaml="- id: a\n- id: @b\n")
    (problem,) = Collection(Item, "*.yaml", root=tmp_path).check()
    assert "line 2, column 7:\n    - id: @b\n          ^" in problem.message


def test_a_yaml_value_can_have_a_tab_behind_it(tmp_path: Path) -> None:
    """It can't be seen in an editor. YAML allows it, but PyYAML's loader in Python doesn't."""
    write(tmp_path, a_yaml="- id: a\t\n  size: 2\t# Small\n")
    store = Store(items=Collection(Item, "*.yaml", root=tmp_path, key="id"))
    assert store.load()["items"].get("a").size == 2
    with pytest.raises(MoveError, match=r"a\.yaml has comments"):
        plan_convert(store, "items", to="json")


def test_a_yaml_record_can_contain_itself(tmp_path: Path) -> None:
    """Looking for repeated fields must not go around in circles."""
    write(tmp_path, a_yaml="- &a\n  id: a\n  size: *a\n")
    (problem,) = Collection(Item, "*.yaml", root=tmp_path).check()
    assert problem.message.startswith("size: ")


def test_a_csv_file_with_semicolons(tmp_path: Path) -> None:
    write(tmp_path, a_csv="id;size\na;1\nb;2\n")
    (problem,) = Collection(Item, "*.csv", root=tmp_path).check()
    assert problem.message == "the columns are separated by semicolons, save it with commas"
    with pytest.raises(MoveError, match="separated by semicolons"):
        plan_import(Store(items=Collection(Item, "b.csv", root=tmp_path)), "items", problem.path)
    write(tmp_path, a_csv="id\na;1\n")
    assert Collection(Item, "*.csv", root=tmp_path).check() == []


def test_get_needs_a_key(tmp_path: Path) -> None:
    (tmp_path / "a.yaml").write_text("- id: a\n")
    with pytest.raises(TypeError, match="needs a collection with a key"):
        Collection(Item, "a.yaml", root=tmp_path).load().get("a")
