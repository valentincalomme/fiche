"""How the text of a file changes, and which files are refused instead of damaged."""

from pathlib import Path
from typing import Any

import pytest

from fiche._files import append, dump, edit, parse, rewrite
from fiche._formats.records import RewriteError

SHARED = "- a: &x one\n  b: *x\n  c: 3\n"  # b repeats the value of a


def changed(name: str, text: str, *records: Any, at: str | None = None) -> str:
    """The text after changing its records to these, which is checked by reading it again."""
    path = Path(name)
    result = edit(path, text, at, None, records)
    assert [raw for *_, raw in parse(path, result, at, None)] == [r for r in records if r]
    return result


def added(name: str, text: str, *fields: Any, at: str | None = None) -> str:
    """The text after adding fields to each record."""
    return rewrite(Path(name), text, at, fields, range(len(fields)))


class TestReading:
    @pytest.mark.parametrize(
        ("name", "text", "at", "message"),
        [
            pytest.param("a.md", "", "x", "doesn't apply to Markdown", id="Markdown has no at"),
            pytest.param(
                "a.md", "---\n- a\n---\n", None, "found list", id="front matter is a list"
            ),
            pytest.param(
                "a.md", "---\nbody: a\n---\n", None, "holds the text below", id="body twice"
            ),
            pytest.param("a.json", "{}", "x", "no top-level entry 'x'", id="at is missing"),
        ],
    )
    def test_a_file_with_another_shape_is_a_problem(
        self, name: str, text: str, at: str | None, message: str
    ) -> None:
        with pytest.raises(ValueError, match=message):
            list(parse(Path(name), text, at, "body"))

    def test_empty_lines_in_csv_are_skipped(self) -> None:
        assert list(parse(Path("a.csv"), "id\n\n1\n", None, None)) == [("line 3", 3, {"id": "1"})]


class TestLines:
    """In a long file, "record 40" would mean counting."""

    @pytest.mark.parametrize(
        ("text", "at", "lines"),
        [
            pytest.param("# Mine\n\n- a: 1\n  b: 2\n\n# Two\n- a: 3\n", None, [3, 7], id="list"),
            pytest.param("x: 1\nitems:\n  - a: 1\n  - a: 2\n", "items", [3, 4], id="list in at"),
            pytest.param("# Mine\na: 1\n", None, [2], id="one record"),
            pytest.param("items:\n  a: 1\n", "items", [2], id="one record in at"),
            pytest.param("[{a: 1}, {a: 2},\n {a: 3}]\n", None, [1, 1, 2], id="in brackets"),
            pytest.param("\ufeff- a: 1\r\n- a: 2\r\n", None, [1, 2], id="Windows line endings"),
            pytest.param("- &x\n  a: 1\n- <<: *x\n  b: 2\n", None, [1, 3], id="merged"),
            pytest.param("- &x {a: 1}\n- *x\n", None, [1, 1], id="an alias has its anchor's line"),
            pytest.param(
                "base: &x\n  items:\n    - a: 1\n<<: *x\n", "items", [3], id="at is merged in"
            ),
            pytest.param(
                "base: &x\n  items: []\n<<: *x\nitems:\n  - a: 1\n",
                "items",
                [5],
                id="at replaces what is merged in",
            ),
        ],
    )
    def test_yaml_records_know_where_they_start(
        self, text: str, at: str | None, lines: list[int]
    ) -> None:
        assert [found.line for found in parse(Path("a.yaml"), text, at, None)] == lines

    @pytest.mark.parametrize(
        ("name", "text"), [("a.json", "\n[{}]"), ("a.toml", "a = 1"), ("a.md", "---\na: 1\n---\n")]
    )
    def test_formats_that_do_not_tell_have_none(self, name: str, text: str) -> None:
        assert [found.line for found in parse(Path(name), text, None, None)] == [None]


class TestAddingFields:
    def test_markdown_without_front_matter_gets_it(self) -> None:
        assert added("a.md", "Hello\n", {"id": "a"}) == "---\nid: a\n---\nHello\n"

    def test_front_matter_with_only_a_comment_keeps_it(self) -> None:
        text = "---\n# To do\n---\nHello\n"
        assert added("a.md", text, {"id": "a"}) == "---\n# To do\nid: a\n---\nHello\n"

    def test_json_below_a_name(self) -> None:
        assert added("a.json", '{"x": [{"a": 1}]}', {"b": 2}, at="x") == '{"x": [{"a": 1, "b": 2}]}'

    def test_a_toml_table_with_one_record(self) -> None:
        text = '[person]\nname = "Ann"\n'
        assert added("a.toml", text, {"age": 3}, at="person") == '[person]\nage = 3\nname = "Ann"\n'

    @pytest.mark.parametrize(
        ("name", "text", "at", "message"),
        [
            pytest.param("a.yaml", "- 1\n", None, "not a mapping", id="a number as a record"),
            pytest.param("a.yaml", "- &x {a: 1}\n", None, "anchor or tag", id="an anchor"),
            pytest.param(
                "a.yaml", "- a: &x 1\n  b: *x\n", None, "is an alias", id="alias at the end"
            ),
            pytest.param("a.toml", "x = {a = 1}\n", "x", r"can't find \[x\]", id="an inline table"),
        ],
    )
    def test_what_is_too_hard_is_refused(
        self, name: str, text: str, at: str | None, message: str
    ) -> None:
        with pytest.raises(RewriteError, match=message):
            added(name, text, {"new": 1}, at=at)

    def test_records_move_when_the_dash_is_on_its_own_line(self) -> None:
        text = "-\n  a: 2\n-\n  a: 1\n"
        assert rewrite(Path("a.yaml"), text, None, [{}, {}], [1, 0]) == "-\n  a: 1\n-\n  a: 2\n"


class TestChangingYaml:
    @pytest.mark.parametrize(
        ("text", "record", "expected"),
        [
            pytest.param("a: 1 # why\n", {"a": 2}, "a: 2 # why\n", id="a file with one record"),
            pytest.param('- a: "x"\n', {"a": "y"}, '- a: "y"\n', id="double quotes"),
            pytest.param("- a: 1\n  b: 2\n", {"b": 2}, "- b: 2\n", id="without the first field"),
            pytest.param(
                SHARED,
                {"a": "one", "b": "one", "c": 4},
                SHARED.replace("3", "4"),
                id="a field next to an alias",
            ),
            pytest.param("- a:\n  b: 2\n", {"a": 1, "b": 2}, "- a: 1\n  b: 2\n", id="no value"),
            pytest.param("- a: |\n    old\n", {"a": "new"}, "- a: new\n", id="a block of text"),
            pytest.param(
                "- a: old\n", {"a": "one\ntwo\n"}, "- a: |\n    one\n    two\n", id="to a block"
            ),
            pytest.param(
                "- a: old # why\n",
                {"a": "one\ntwo"},
                '- a: "one\\ntwo" # why\n',
                id="no block if it would lose a comment",
            ),
            pytest.param("- a: old\n", {"a": "\n"}, '- a: "\\n"\n', id="only an empty line"),
        ],
    )
    def test_the_rest_stays_as_it_is(self, text: str, record: Any, expected: str) -> None:
        assert changed("a.yaml", text, record) == expected

    @pytest.mark.parametrize(
        ("text", "record", "message"),
        [
            pytest.param("- <<: {a: 1}\n  b: 2\n", {"a": 1, "b": 3}, "uses <<", id="merged fields"),
            pytest.param("- a: 1\n  b: 2\n", {"b": 3}, "at once", id="change and remove a field"),
            pytest.param(SHARED, {"a": "one", "b": "two", "c": 3}, "b is an alias", id="an alias"),
            pytest.param(SHARED, {"a": "two", "b": "one", "c": 3}, "anchor or tag", id="an anchor"),
            pytest.param(SHARED, {"a": "one", "c": 3}, "an alias", id="remove an alias"),
            pytest.param("- a:\n    # why\n    - 1\n", {"a": []}, "would be lost", id="a comment"),
            pytest.param(
                "- a: | # why\n    text\n", {"a": "new"}, "can't change", id="a comment at a block"
            ),
            pytest.param("- a: &x [1]\n  b: *x\n", {"a": [1, 2], "b": [1]}, "tag", id="a list"),
            pytest.param("- {a: 1, b: 2 # c\n  }\n", {"a": 1}, "# sign", id="a comment in braces"),
            pytest.param("- a: 1\n  b: 2\n", {}, "nothing would be left", id="remove every field"),
            pytest.param(
                "- a: 1\n  b: 2\n  c: 3\n", {"c": 3}, "can't remove", id="remove the first two"
            ),
            pytest.param(
                "- a: 1\n  # About b\n  b: 2\n",
                {"b": 2},
                "lose its place",
                id="a comment below the first",
            ),
        ],
    )
    def test_what_is_too_hard_is_refused(self, text: str, record: Any, message: str) -> None:
        with pytest.raises(RewriteError, match=message):
            changed("a.yaml", text, record)


class TestChangingYamlLists:
    @pytest.mark.parametrize(
        ("text", "items", "expected"),
        [
            pytest.param("- a: [1, 2,]\n", [1, 2, 3], "- a: [1, 2, 3,]\n", id="more in brackets"),
            pytest.param("- a: []\n", [1, 2], "- a: [1, 2]\n", id="the first in brackets"),
            pytest.param("- a: [1, 2, 3]\n", [9, 8], "- a: [9, 8]\n", id="others in brackets"),
            pytest.param(
                "- a: [1]\n", [2, "x, y"], "- a: [2, 'x, y']\n", id="an item with a comma"
            ),
            pytest.param(
                "- a:\n    - 1 # one\n  b: 2\n",
                [1, 2],
                "- a:\n    - 1 # one\n    - 2\n  b: 2\n",
                id="more lines keep the comments",
            ),
            pytest.param("- a:\n  - 1", [1, 2], "- a:\n  - 1\n  - 2\n", id="no final line break"),
            pytest.param(
                "- a:\n    - 1\n    - 2\n  b: 2\n",
                [3],
                "- a:\n    - 3\n  b: 2\n",
                id="other lines are as far to the right",
            ),
        ],
    )
    def test_keep_their_style(self, text: str, items: list[Any], expected: str) -> None:
        rest = {"b": 2} if "b: 2" in text else {}
        assert changed("a.yaml", text, {"a": items, **rest}) == expected


class TestChangingToml:
    def test_a_table_with_one_record(self) -> None:
        text = '[person]\nname = "Ann" # short\n'
        expected = text.replace("Ann", "Bo")
        assert changed("a.toml", text, {"name": "Bo"}, at="person") == expected

    def test_a_text_of_several_lines_with_a_number_sign(self) -> None:
        text = '[[x]]\na = """\n# one\ntwo"""\nb = 1\n'
        assert changed("a.toml", text, {"a": "new", "b": 1}, at="x") == '[[x]]\na = "new"\nb = 1\n'

    @pytest.mark.parametrize(
        ("text", "record", "message"),
        [
            pytest.param(
                "[[x]]\n[x.y]\na = 1\n",
                {"y": {"a": 2}},
                "table of its own",
                id="a table in a record",
            ),
            pytest.param(
                "[[x]]\na = [ # why\n  1,\n]\n",
                {"a": [2]},
                "would be lost",
                id="a comment in a list",
            ),
            pytest.param(
                '[[x]]\na = """\nb = [\n"""\nb = 1\n',
                {"a": "b = [\n", "b": 2},
                "can't find the end",
                id="a text that looks like a field",
            ),
        ],
    )
    def test_what_is_too_hard_is_refused(self, text: str, record: Any, message: str) -> None:
        with pytest.raises(RewriteError, match=message):
            changed("a.toml", text, record, at="x")


class TestAddingRecords:
    def test_the_first_record_of_an_empty_json_list(self) -> None:
        assert append(Path("a.json"), "[]", None, [{"a": 1}]) == '[\n  {\n    "a": 1\n  }\n]\n'

    def test_nested_data_in_toml(self) -> None:
        expected = '[[x]]\na = {b = 1, c = "d"}\n'
        assert append(Path("a.toml"), "", "x", [{"a": {"b": 1, "c": "d"}}]) == expected

    @pytest.mark.parametrize(
        ("name", "text", "message"),
        [
            pytest.param("a.jsonc", "[] // none", "only be read", id="JSON with comments"),
            pytest.param("a.json", "{}", "a single record", id="JSON with one record"),
            pytest.param("a.yaml", "a: 1\n", "a single record", id="YAML with one record"),
            pytest.param("a.yaml", "[{a: 1}]\n", r"inside \[ \]", id="a YAML list in brackets"),
            pytest.param("a.toml", "", "needs a name", id="TOML without a name"),
            pytest.param("a.md", "", "a single record", id="Markdown"),
        ],
    )
    def test_a_file_without_room_is_refused(self, name: str, text: str, message: str) -> None:
        with pytest.raises(RewriteError, match=message):
            append(Path(name), text, None, [{"a": 2}])

    @pytest.mark.parametrize(
        ("name", "record", "message"),
        [
            pytest.param("a.md", {}, "a single record", id="a list in Markdown"),
            pytest.param("a.xml", {}, "unsupported file type '.xml'", id="an unknown format"),
            pytest.param(
                "a.toml", {"a": [None]}, "can't hold an empty value", id="nothing in TOML"
            ),
        ],
    )
    def test_a_format_that_does_not_fit_is_refused(
        self, name: str, record: Any, message: str
    ) -> None:
        with pytest.raises(ValueError, match=message):
            dump(Path(name), [record], "x", None, many=True)


def test_json_with_comments_can_only_be_read() -> None:
    with pytest.raises(RewriteError, match="only be read"):
        changed("a.jsonc", '[{"a": 1}] // one', {"a": 2})
