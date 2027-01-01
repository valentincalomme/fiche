"""What holds for every file format, and what it takes to add one.

The tests of the formats themselves are with the subject that they are about.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from fiche.__main__ import main
from fiche._files import append, dump, edit, format_of, holds_list, parse, rewrite
from fiche._formats.base import FORMATS
from fiche.formats import (
    Editor,
    FieldAdder,
    Format,
    Found,
    Line,
    ListEditor,
    ListOfOne,
    Parser,
    RawRecord,
    RewriteError,
    delimited,
    lines,
    register,
)

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator, Mapping


PAGE = Path(__file__).parent.parent / "docs/reference/formats.md"
TOOLS = """
from typing import Annotated
from fiche import Key, Record, Store

store = Store(".")

@store.collection("tools.*", name="tools")
class Tool(Record):
    id: Annotated[str, Key()]
    stars: int = 0
"""


BUILT_IN = {suffix: format_of(Path(f"a{suffix}")) for suffix in FORMATS}
EACH_FORMAT = pytest.mark.parametrize(("suffix", "one"), BUILT_IN.items())


def sample(suffix: str, one: Format) -> tuple[Path, str, list[dict[str, str]], str | None]:
    """A new file with two records if the format can hold them: its path, text, records and `at`."""
    path = Path(f"a{suffix}")
    at = "items" if one.lists else None
    records = [{"id": "b"}, {"id": "a"}]
    if one.named:
        records = [{**record, "name": "é, 'x'"} for record in records]
    if one.lists is None:
        records = records[:1]
    return path, dump(path, records, at, None, many=one.lists is not None), records, at


def raws(path: Path, text: str, at: str | None) -> list[Any]:
    body = None if format_of(path).named else "id"
    return [found.raw for found in parse(path, text, at, body)]


class TestEveryFormat:
    """Code that uses a format doesn't know which one it has, so they all keep these promises."""

    @EACH_FORMAT
    def test_reads_what_it_wrote(self, suffix: str, one: Format) -> None:
        path, text, records, at = sample(suffix, one)
        assert raws(path, text, at) == records

    @EACH_FORMAT
    def test_writes_a_file_with_one_record(self, suffix: str, one: Format) -> None:
        path, _, records, at = sample(suffix, one)
        assert raws(path, dump(path, records[:1], at, None, many=False), at) == records[:1]

    @EACH_FORMAT
    def test_keeps_a_text_without_changes(self, suffix: str, one: Format) -> None:
        path, text, records, at = sample(suffix, one)
        text = text.replace("\n", "\r\n")
        body = None if one.named else "id"
        assert edit(path, text, at, body, records) == text
        assert rewrite(path, text, at, [{} for _ in records], range(len(records))) == text

    @EACH_FORMAT
    def test_either_takes_more_records_or_says_that_it_holds_one(
        self, suffix: str, one: Format
    ) -> None:
        path, text, records, at = sample(suffix, one)
        assert holds_list(path, text, at) is (one.lists is not None)
        if one.lists is None:
            with pytest.raises(ValueError, match="a single record"):
                append(path, text, at, records)
        else:
            assert raws(path, append(path, text, at, records), at) == records * 2

    @pytest.mark.parametrize(("suffix", "one"), [(s, f) for s, f in BUILT_IN.items() if f.lists])
    def test_sorts_and_removes_records(self, suffix: str, one: Format) -> None:
        path, text, records, at = sample(suffix, one)
        assert raws(path, rewrite(path, text, at, [{}, {}], [1, 0]), at) == records[::-1]
        body = None if one.named else "id"
        assert raws(path, edit(path, text, at, body, [None, records[1]]), at) == records[1:]

    @pytest.mark.parametrize(
        ("name", "text"),
        [
            ("a.yaml", "a: ["),
            ("a.toml", "a ="),
            ("a.json", "["),
            ("a.jsonc", "[ // none"),
            ("a.jsonl", "{"),
            ("a.csv", 'a\n"b'),
            ("a.tsv", 'a\n"b'),
            ("a.md", "---\na: [\n---\n"),
        ],
    )
    def test_reports_a_broken_file_in_the_same_way(self, name: str, text: str) -> None:
        # So nothing outside of a format has to know the errors of its parser
        with pytest.raises(ValueError, match=r"."):
            list(parse(Path(name), text, None, None))

    def test_is_in_the_documentation(self) -> None:
        rows = re.findall(r"^\| [^|]+ \| (`\.[^|]+) \|", PAGE.read_text("utf-8"), re.MULTILINE)
        documented = re.findall(r"`([^`]+)`", " ".join(rows))
        assert sorted(documented) == sorted(FORMATS)


class RecfileParser(Parser):
    """Reads a small part of GNU recfiles: `name: value`, and an empty line between records."""

    def parse(self, text: str) -> Iterator[Found]:
        for number, block in enumerate(text.split("\n\n"), start=1):
            fields = dict(line.split(": ", 1) for line in block.strip().split("\n"))
            yield Found(f"record {number}", None, fields)


@dataclass
class RecfileList(ListEditor):
    parser: Parser

    def write(self, records: Iterable[RawRecord]) -> str:
        return "\n".join("".join(f"{k}: {v}\n" for k, v in r.items()) for r in records)

    def append(self, text: str, records: Iterable[RawRecord]) -> str:
        return "\n".join([text, self.write(records)])

    def arrange(self, text: str, order: Iterable[int]) -> str:
        old = list(self.parser.parse(text))
        return self.write(old[i].raw for i in order)


@dataclass
class RecfileEditor(Editor):
    parser: Parser
    lists: RecfileList

    def change(self, text: str, changed: Mapping[int, RawRecord]) -> str:
        old = enumerate(self.parser.parse(text))
        return self.lists.write(changed.get(i, found.raw) for i, found in old)


@dataclass
class RecfileFieldAdder(FieldAdder):
    parser: Parser
    lists: RecfileList

    def add(self, text: str, additions: Iterable[RawRecord]) -> str:
        pairs = zip(self.parser.parse(text), additions, strict=True)
        return self.lists.write({**found.raw, **new} for found, new in pairs)


def recfile() -> Format:
    parser = RecfileParser()
    lists = RecfileList(parser)
    return Format(
        parser=parser,
        editor=RecfileEditor(parser, lists),
        writer=ListOfOne(lists),
        lists=lists,
        fields=RecfileFieldAdder(parser, lists),
        typed=False,
    )


RECFILE = recfile()


class NameLine(Line):
    def read(self, line: str) -> dict[str, str]:
        return {"name": line}

    def write(self, record: RawRecord) -> str:
        return str(record["name"])


class TestANewFormat:
    """One format that is registered is enough for every command."""

    @pytest.fixture(autouse=True)
    def tools(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setitem(FORMATS, ".rec", RECFILE)
        monkeypatch.chdir(tmp_path)
        Path("data.py").write_text(TOOLS, encoding="utf-8")
        Path("pyproject.toml").write_text('[tool.fiche]\nstore = "data.py"\n', encoding="utf-8")
        Path("tools.rec").write_text("id: git\nstars: 5\n\nid: uv\nstars: 4\n", encoding="utf-8")

    def test_is_checked(self, capsys: pytest.CaptureFixture[str]) -> None:
        assert main(["check"]) == 0
        Path("tools.rec").write_text("id: git\nstars: many\n", encoding="utf-8")
        assert main(["check"]) == 1
        assert "tools.rec: record 1: stars: Input should be" in capsys.readouterr().out

    def test_is_changed(self) -> None:
        assert main(["add", "tools", "id=just"]) == 0
        assert main(["set", "tools", "git", "stars=6"]) == 0
        assert main(["delete", "tools", "uv", "--yes"]) == 0
        assert Path("tools.rec").read_text(encoding="utf-8") == "id: git\nstars: 6\n\nid: just\n"

    def test_is_converted_both_ways(self) -> None:
        text = Path("tools.rec").read_text(encoding="utf-8")
        assert main(["convert", "tools", "--to", "yaml"]) == 0
        assert (
            Path("tools.yaml").read_text(encoding="utf-8")
            == "- id: git\n  stars: 5\n- id: uv\n  stars: 4\n"
        )
        assert main(["convert", "tools", "--to", "rec"]) == 0
        assert Path("tools.rec").read_text(encoding="utf-8") == text

    def test_is_imported(self) -> None:
        Path("more.rec").write_text("name: ty\n", encoding="utf-8")
        assert main(["import", "tools", "more.rec", "--map", "name=id"]) == 0
        assert Path("tools.rec").read_text(encoding="utf-8").endswith("\nid: ty\n")


class TestRegistering:
    def test_the_last_format_of_an_extension_counts(self, monkeypatch: pytest.MonkeyPatch) -> None:
        # So a notebook can run a cell again, and a project can replace a format of fiche
        monkeypatch.setitem(FORMATS, ".csv", FORMATS[".csv"])
        register(".csv", delimited(";"))
        assert dump(Path("a.csv"), [{"a": 1, "b": 2}], None, None, many=True) == "a;b\n1;2\n"

    @pytest.mark.parametrize("suffix", ["", "rec", ".REC", ".tar.gz"])
    def test_an_extension_that_never_matches_is_refused(self, suffix: str) -> None:
        with pytest.raises(TypeError, match="in lowercase, with one dot"):
            register(suffix, RECFILE)


def test_a_format_without_room_for_more_fields_says_so(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(FORMATS, ".names", lines(NameLine()))
    with pytest.raises(RewriteError, match="there is no place for id in this format"):
        rewrite(Path("a.names"), "git\n", None, [{"id": "a"}], [0])


def test_a_record_does_not_go_to_a_file_that_fiche_can_not_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    Path("data.py").write_text(TOOLS, encoding="utf-8")
    Path("tools.yaml").write_text("- id: git\n", encoding="utf-8")
    assert main(["add", "tools", "id=uv", "--file", "tools.xml", "--store", "data.py"]) == 1
    assert "tools.xml: unsupported file type '.xml'" in capsys.readouterr().err
    assert not Path("tools.xml").exists()
