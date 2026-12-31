"""Text files, where each line is a record with a single value."""

from pathlib import Path
from typing import Annotated, Any

import pytest
from pydantic import BaseModel, Field, HttpUrl

from fiche import Collection, Key, Ref, Store, Unique
from fiche._files import RewriteError, append
from fiche._fix import plan, write
from fiche._links import plan_delete, plan_rename
from fiche._move import MoveError, plan_convert, plan_import
from fiche._skill import write_skill


class Link(BaseModel):
    url: Annotated[HttpUrl, Unique()]


class Tag(BaseModel):
    tag: Annotated[str, Key()] = Field(alias="name")


class Page(BaseModel):
    title: str
    tags: list[Annotated[str, Ref("tags")]] = []


class Bookmark(BaseModel):
    url: str
    read: bool = False


def text(folder: Path, name: str, content: str | None = None) -> str:
    if content is not None:
        (folder / name).write_bytes(content.encode())
    return (folder / name).read_bytes().decode()


def tags(folder: Path, **settings: Any) -> Collection[Tag]:
    return Collection(Tag, "tags.txt", root=folder, **settings)


class TestReading:
    def test_makes_a_record_of_each_line(self, tmp_path: Path) -> None:
        text(tmp_path, "links.txt", "https://a.org\nhttps://b.org\n")
        links = Collection(Link, "links.txt", root=tmp_path).load()
        assert [str(link.url) for link in links] == ["https://a.org/", "https://b.org/"]

    def test_ignores_empty_lines_and_spaces(self, tmp_path: Path) -> None:
        text(tmp_path, "tags.txt", "\ufeffgit\r\n\r\n  code review \r\n# not a comment")
        assert [t.tag for t in tags(tmp_path).load()] == ["git", "code review", "# not a comment"]

    def test_names_the_line_of_a_problem(self, tmp_path: Path) -> None:
        text(tmp_path, "links.txt", "https://a.org\n\nnot a link\nhttps://a.org/\n")
        problems = Collection(Link, "links.txt", root=tmp_path).check()
        assert [p.where for p in problems] == ["line 3", "line 4"]
        assert "valid URL" in problems[0].message
        assert "is already used" in problems[1].message

    def test_refuses_a_class_with_more_fields(self, tmp_path: Path) -> None:
        text(tmp_path, "links.txt", "https://a.org\n")
        (problem,) = Collection(Bookmark, "links.txt", root=tmp_path).check()
        assert "exactly one field, and Bookmark has 2" in problem.message


class TestChanging:
    def test_sorts_the_lines(self, tmp_path: Path) -> None:
        text(tmp_path, "tags.txt", "git\r\ncode\r\n")
        write(plan({"tags": tags(tmp_path, sort="tag")}, {"sort"}))
        assert text(tmp_path, "tags.txt") == "code\r\ngit\r\n"

    def test_renames_and_deletes_a_value_where_it_is(self, tmp_path: Path) -> None:
        text(tmp_path, "tags.txt", "git\n\n  python  \nrust")
        text(tmp_path, "pages.yaml", "- title: A\n  tags: [git]\n")
        store = Store(tags=tags(tmp_path), pages=Collection(Page, "pages.yaml", root=tmp_path))
        write(plan_rename(store, "tags", "git", "Git").changes)
        write(plan_delete(store, "tags", ["rust"]).changes)
        assert text(tmp_path, "tags.txt") == "Git\n\n  python  \n"
        assert text(tmp_path, "pages.yaml") == "- title: A\n  tags: [Git]\n"

    @pytest.mark.parametrize("value", ["", " a", "a\nb", None, ["a"]])
    def test_refuses_a_value_that_would_read_back_differently(self, value: object) -> None:
        with pytest.raises(RewriteError, match="doesn't fit on a line"):
            append(Path("x.txt"), "", None, [{"tag": value}])

    def test_refuses_a_record_without_a_value(self) -> None:
        with pytest.raises(RewriteError, match="without a value"):
            append(Path("x.txt"), "", None, [{}])


class TestMoving:
    @pytest.mark.parametrize("other", ["yaml", "csv", "json", "jsonl"])
    def test_converts_to_another_format_and_back(self, tmp_path: Path, other: str) -> None:
        text(tmp_path, "tags.txt", "git\n007\n")
        write(plan_convert(Store(tags=tags(tmp_path)), "tags", to=other).changes)
        assert not (tmp_path / "tags.txt").exists()
        converted = Collection(Tag, f"tags.{other}", root=tmp_path)
        write(plan_convert(Store(tags=converted), "tags", to="txt").changes)
        assert text(tmp_path, "tags.txt") == "git\n007\n"

    def test_imports_into_a_class_with_one_field(self, tmp_path: Path) -> None:
        text(tmp_path, "tags.txt", "git")
        text(tmp_path, "more.txt", "rust\n")
        write(plan_import(Store(tags=tags(tmp_path)), "tags", tmp_path / "more.txt").changes)
        assert text(tmp_path, "tags.txt") == "git\nrust\n"

    def test_imports_into_a_class_with_more_fields(self, tmp_path: Path) -> None:
        text(tmp_path, "all.yaml", "- url: https://a.org\n")
        text(tmp_path, "more.txt", "https://b.org\n")
        store = Store(all=Collection(Bookmark, "all.yaml", root=tmp_path))
        with pytest.raises(MoveError, match="url: Field required"):
            plan_import(store, "all", tmp_path / "more.txt")
        write(plan_import(store, "all", tmp_path / "more.txt", names={"value": "url"}).changes)
        assert text(tmp_path, "all.yaml") == "- url: https://a.org\n- url: https://b.org\n"


def test_the_skill_tells_agents_to_leave_out_the_field_name(tmp_path: Path) -> None:
    paths = write_skill({"tags": tags(tmp_path)}, tmp_path / "store.py", tmp_path)
    assert "each line is one value, without a field name" in paths[0].read_text(encoding="utf-8")
