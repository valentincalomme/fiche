import sqlite3
from pathlib import Path
from typing import Annotated, Any

import pytest
from pydantic import BaseModel, HttpUrl, create_model
from typing_extensions import TypeAliasType

from fiche import Collection, Key, Ref, Store, Unique, content_hash, slug


class Skill(BaseModel, extra="forbid"):
    id: Annotated[str, Key(slug("name"))]
    name: str


class Link(BaseModel, extra="forbid"):
    title: Annotated[str, Unique()]
    url: Annotated[HttpUrl, Unique()] | None = None
    skill: Annotated[str, Ref("skills")] | None = None


def test_key_from_the_model(tmp_path: Path) -> None:
    (tmp_path / "a.yaml").write_text("- {id: python, name: Python}\n- {name: Git}\n")
    skills = Collection(Skill, "*.yaml", root=tmp_path)
    assert (skills.key, skills.generate) == ("id", slug("name"))
    (problem,) = skills.check()
    assert problem.fixable
    assert problem.message == "id: missing"
    (tmp_path / "a.yaml").write_text("- {id: git, name: Python}\n- {id: git, name: Git}\n")
    assert "id: 'git' is already used" in str(skills.check()[0])


def test_each_unique_field_counts_on_its_own(tmp_path: Path) -> None:
    file = tmp_path / "links.yaml"
    links = Collection(Link, "links.yaml", root=tmp_path)
    assert links.unique == (("title",), ("url",))
    file.write_text("- {title: A}\n- {title: B}\n- {title: C, url: https://c.org}\n")
    assert links.check() == []
    file.write_text("- {title: A, url: https://a.org}\n- {title: B, url: https://a.org}\n")
    assert "url: 'https://a.org/' is already used" in str(links.check()[0])
    file.write_text("- {title: A, url: https://a.org}\n- {title: A, url: https://b.org}\n")
    assert "title: 'A' is already used" in str(links.check()[0])


def test_links_and_sqlite_use_the_model(tmp_path: Path) -> None:
    (tmp_path / "skills.yaml").write_text("- {id: python, name: Python}\n")
    (tmp_path / "links.yaml").write_text("- {title: A, url: https://a.org, skill: python}\n")
    store = Store(
        skills=Collection(Skill, "skills.yaml", root=tmp_path),
        links=Collection(Link, "links.yaml", root=tmp_path),
    )
    store.load().to_sqlite(tmp_path / "data.db")
    database = sqlite3.connect(tmp_path / "data.db")
    (sql,) = database.execute("SELECT sql FROM sqlite_master WHERE name = 'links'").fetchone()
    database.close()
    assert 'UNIQUE ("title")' in sql
    assert 'UNIQUE ("url")' in sql
    assert 'REFERENCES "skills" ("id")' in sql


def test_the_collection_adds_to_the_model() -> None:
    class Page(BaseModel):
        id: Annotated[str, Key()]
        folder: str
        title: Annotated[str, Unique()]

    pages = Collection(Page, "*", key="id", generate=slug("title"), unique=["folder", "title"])
    assert (pages.key, pages.generate) == ("id", slug("title"))
    assert pages.unique == (("folder", "title"), ("title",))
    assert Collection(Page, "*", unique="title").unique == (("title",),)
    assert Collection(Skill, "*", generate=slug("name")).generate == slug("name")


def test_the_collection_cannot_contradict_the_model() -> None:
    with pytest.raises(TypeError, match="key is 'name', but the Key of Skill is 'id'"):
        Collection(Skill, "*", key="name")
    with pytest.raises(TypeError, match="Skill already says how to generate 'id'"):
        Collection(Skill, "*", generate=content_hash("name"))


def test_a_model_of_its_own_can_inherit_the_key() -> None:
    class Language(Skill):
        level: int

    assert Collection(Language, "*").key == "id"


@pytest.mark.parametrize(
    ("annotation", "message"),
    [
        (Annotated[str, Key], r"M.x: write Key\(\), with parentheses"),
        (Annotated[str, Unique] | None, r"M.x: write Unique\(\), with parentheses"),
        (list[Annotated[str, Unique()]], r"M.x: Unique\(\) has to be on the whole field"),
        (Annotated[str, Key()] | int, r"M.x: Key\(\) has to be on the whole field"),
        (Annotated[str, Key(slug("nope"))], "M has no field 'nope'"),
    ],
)
def test_misplaced_markers(annotation: Any, message: str) -> None:
    with pytest.raises(TypeError, match=message):
        Collection(create_model("M", x=(annotation, ...)), "*")


def test_one_key() -> None:
    with pytest.raises(TypeError, match="M has more than one Key: a, b"):
        Collection(create_model("M", a=Annotated[str, Key()], b=Annotated[str, Key()]), "*")
    with pytest.raises(TypeError, match="takes a generator"):
        # The mistake is the point
        # ty: ignore[invalid-argument-type]
        Key("name")


def test_generators_need_a_key_and_a_field() -> None:
    with pytest.raises(TypeError, match="generate needs a key"):
        Collection(create_model("M", a=str), "*", generate=slug("a"))
    with pytest.raises(TypeError, match="name at least one field"):
        slug()


def test_a_named_type_can_hold_a_marker() -> None:
    """The same as `type Id = Annotated[str, Key()]`, which Python 3.11 can't read."""
    # `type` can't be used here, and only that makes ty happy
    # ty: ignore[invalid-type-alias-type]
    name: Any = TypeAliasType("Id", Annotated[str, Key()])
    assert Collection(create_model("M", id=(name, ...)), "*").key == "id"


def test_a_type_that_is_not_defined_yet() -> None:
    class Early(BaseModel):
        # That it doesn't exist is the point
        # ty: ignore[unresolved-reference]
        # For Ruff too
        # ruff: ignore[undefined-name]
        later: "Later"

    with pytest.raises(TypeError, match="Early uses Later, which isn't defined yet"):
        Collection(Early, "*")
