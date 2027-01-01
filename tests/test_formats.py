"""What holds for every file format, and what it takes to add one.

The tests of the formats themselves are with the subject that they are about.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from fiche import _files
from fiche.__main__ import main
from fiche._files import FORMATS, append, dump, edit, format_of, holds_list, parse, rewrite
from fiche._formats._base import Found, Rows

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping, Sequence

    from fiche._formats._base import Format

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


def name_of(one: Format) -> str:
    return type(one).__name__


EACH_FORMAT = pytest.mark.parametrize("one", FORMATS, ids=name_of)


def sample(one: Format) -> tuple[Path, str, list[dict[str, str]], str | None]:
    """A new file with two records if the format can hold them: its path, text, records and `at`."""
    path = Path(f"a{one.suffixes[0]}")
    at = None if one.single else "items"
    records = [{"id": "b"}, {"id": "a"}]
    if one.named:
        records = [{**record, "name": "é, 'x'"} for record in records]
    if one.single:
        records = records[:1]
    return path, dump(path, records, at, None, many=not one.single), records, at


def raws(path: Path, text: str, at: str | None) -> list[Any]:
    body = None if format_of(path).named else "id"
    return [found.raw for found in parse(path, text, at, body)]


class TestEveryFormat:
    """Code that uses a format doesn't know which one it has, so they all keep these promises."""

    @EACH_FORMAT
    def test_reads_what_it_wrote(self, one: Format) -> None:
        path, text, records, at = sample(one)
        assert raws(path, text, at) == records

    @EACH_FORMAT
    def test_keeps_a_text_without_changes(self, one: Format) -> None:
        path, text, records, at = sample(one)
        text = text.replace("\n", "\r\n")
        body = None if one.named else "id"
        assert edit(path, text, at, body, records) == text
        assert rewrite(path, text, at, [{} for _ in records], range(len(records))) == text

    @EACH_FORMAT
    def test_either_takes_more_records_or_says_that_it_holds_one(self, one: Format) -> None:
        path, text, records, at = sample(one)
        assert holds_list(path, text, at) is not one.single
        if one.single:
            with pytest.raises(ValueError, match="a single record"):
                append(path, text, at, records)
        else:
            assert raws(path, append(path, text, at, records), at) == records * 2

    @pytest.mark.parametrize("one", [f for f in FORMATS if not f.single], ids=name_of)
    def test_sorts_and_removes_records(self, one: Format) -> None:
        path, text, records, at = sample(one)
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

    def test_has_extensions_of_its_own(self) -> None:
        found = _files.suffixes()
        assert len(found) == len(set(found))

    def test_is_in_the_documentation(self) -> None:
        rows = re.findall(r"^\| [^|]+ \| (`\.[^|]+) \|", PAGE.read_text("utf-8"), re.MULTILINE)
        documented = re.findall(r"`([^`]+)`", " ".join(rows))
        assert sorted(documented) == sorted(_files.suffixes())


class Recfile(Rows):
    """A small part of GNU recfiles: `name: value` lines, and an empty line between records."""

    suffixes = (".rec",)
    typed = False

    def parse(
        self, text: str, at: str | None, body: str | None, *, strict: bool
    ) -> Iterator[Found]:
        for number, block in enumerate(text.split("\n\n"), start=1):
            if block.strip():
                fields = dict(line.split(": ", 1) for line in block.strip().split("\n"))
                yield Found(f"record {number}", None, fields)

    def rewrite(
        self,
        text: str,
        at: str | None,
        additions: Sequence[Mapping[str, Any]],
        order: Sequence[int],
    ) -> str:
        old = [found.raw for found in self.parse(text, at, None, strict=True)]
        return self.append("", at, [{**old[i], **additions[i]} for i in order])

    def edit(
        self,
        text: str,
        at: str | None,
        body: str | None,
        old: Sequence[Any],
        new: Sequence[Any | None],
    ) -> str:
        return self.append("", at, [record for record in new if record is not None])

    def append(self, text: str, at: str | None, records: Sequence[Mapping[str, Any]]) -> str:
        blocks = ["".join(f"{k}: {v}\n" for k, v in record.items()) for record in records]
        return "\n".join([*([text] if text else []), *blocks])


class TestANewFormat:
    """One class and a place in FORMATS are enough for every command."""

    @pytest.fixture(autouse=True)
    def tools(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(_files, "FORMATS", (*FORMATS, Recfile()))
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


def test_a_record_does_not_go_to_a_file_that_fiche_can_not_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    Path("data.py").write_text(TOOLS, encoding="utf-8")
    Path("tools.yaml").write_text("- id: git\n", encoding="utf-8")
    assert main(["add", "tools", "id=uv", "--file", "tools.xml", "--store", "data.py"]) == 1
    assert "tools.xml: unsupported file type '.xml'" in capsys.readouterr().err
    assert not Path("tools.xml").exists()
