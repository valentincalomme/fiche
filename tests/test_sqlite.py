import sqlite3
from contextlib import closing
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any

import pytest
from pydantic import BaseModel

from fiche import Collection, Ref, Store
from fiche._sqlite import SqliteError


class Skill(BaseModel):
    id: str


class Place(BaseModel):
    city: str


class Project(BaseModel):
    id: str
    started: date
    done: bool = False
    size: int | None = None
    place: Place | None = None
    skills: Annotated[list[str], Ref("skills")] = []
    parent: Annotated[str, Ref("projects")] | None = None


class Link(BaseModel):
    url: str | None = None
    group: str = ""


def make(root: Path) -> Store:
    (root / "skills.yaml").write_text("[{id: b}, {id: a}]")
    (root / "projects.yaml").write_text(
        "- {id: x, started: 2026-01-02, parent: y, skills: [a, b], place: {city: Gent}}\n"
        "- {id: y, started: 2025-01-02, size: 3, done: true}\n"
    )
    (root / "links.csv").write_text("url,group\nu,1\n,2\n,3\n")
    return Store(
        projects=Collection(Project, "projects.yaml", root=root, key="id"),
        skills=Collection(Skill, "skills.yaml", root=root, key="id"),
        links=Collection(Link, "links.csv", root=root, unique="url"),
    )


def query(path: Path, sql: str) -> list[Any]:
    with closing(sqlite3.connect(path)) as database:
        database.execute("PRAGMA foreign_keys = ON")
        return database.execute(sql).fetchall()


def test_tables(tmp_path: Path) -> None:
    path = tmp_path / "out" / "data.db"
    store = make(tmp_path)
    store.load().to_sqlite(path)
    store.load().to_sqlite(path, with_source=True)  # replaces its own
    assert query(path, 'SELECT id, started, done, size, parent, "_file" FROM projects') == [
        ("x", "2026-01-02", 0, None, "y", "projects.yaml"),
        ("y", "2025-01-02", 1, 3, None, "projects.yaml"),
    ]
    assert query(path, "SELECT place ->> 'city' FROM projects WHERE id = 'x'") == [("Gent",)]
    joined = "SELECT s.id FROM projects_skills ps JOIN skills s ON s.id = ps.target"
    assert query(path, f"{joined} WHERE ps.record = 'x' ORDER BY ps.position") == [("a",), ("b",)]
    assert query(path, "SELECT count(*) FROM links") == [(3,)]
    assert list((tmp_path / "out").iterdir()) == [path]


@pytest.mark.parametrize(
    "sql",
    [
        "INSERT INTO skills VALUES ('a')",
        "INSERT INTO links (url) VALUES ('u')",
        "UPDATE projects SET parent = 'gone'",
        "INSERT INTO projects_skills VALUES ('x', 9, 'gone')",
    ],
)
def test_rules_become_constraints(tmp_path: Path, sql: str) -> None:
    make(tmp_path).load().to_sqlite(tmp_path / "data.db")
    with pytest.raises(sqlite3.IntegrityError):
        query(tmp_path / "data.db", sql)


class Page(BaseModel):
    project: Annotated[str, Ref("projects")]
    language: str
    author: Annotated[str, Ref("skills")]


class TestLookingUpWhatRefersToARecord:
    """Without an index, SQLite reads the whole table to find them."""

    @pytest.mark.parametrize(
        "condition",
        [
            pytest.param("projects WHERE parent = 'y'", id="a reference"),
            pytest.param("projects_skills WHERE target = 'a'", id="a list of references"),
        ],
    )
    def test_uses_an_index(self, tmp_path: Path, condition: str) -> None:
        make(tmp_path).load().to_sqlite(tmp_path / "data.db")
        ((*_, plan),) = query(tmp_path / "data.db", f"EXPLAIN QUERY PLAN SELECT * FROM {condition}")
        assert plan.startswith("SEARCH"), plan

    def test_adds_no_index_where_sqlite_already_makes_one(self, tmp_path: Path) -> None:
        store = make(tmp_path)
        (tmp_path / "pages.csv").write_text("project,language,author\nx,en,a\n")
        pages = Collection(
            Page, "pages.csv", root=tmp_path, key="author", unique=("project", "language")
        )
        Store(**store.collections, pages=pages).load().to_sqlite(tmp_path / "data.db")
        made = "SELECT name FROM sqlite_schema WHERE type = 'index' AND sql IS NOT NULL"
        assert query(tmp_path / "data.db", f"{made} AND tbl_name = 'pages'") == []


def test_other_files_are_not_replaced(tmp_path: Path) -> None:
    data = make(tmp_path).load()
    (tmp_path / "mine.db").touch()
    query(tmp_path / "mine.db", "CREATE TABLE t (x)")
    for name in ("mine.db", "links.csv"):
        before = (tmp_path / name).read_bytes()
        with pytest.raises(SqliteError):
            data.to_sqlite(tmp_path / name)
        assert (tmp_path / name).read_bytes() == before


class Tree(BaseModel):
    name: str | int
    parts: list["Tree"] = []


def test_a_model_that_contains_itself(tmp_path: Path) -> None:
    (tmp_path / "a.yaml").write_text("- {name: oak, parts: [{name: 1}]}\n")
    store = Store(trees=Collection(Tree, "a.yaml", root=tmp_path))
    store.load().to_sqlite(tmp_path / "a.db")
    ((name, parts),) = query(tmp_path / "a.db", "SELECT * FROM trees")
    assert name == "oak"
    assert '"name": 1' in parts


class Size(BaseModel):
    size: Decimal


class Shoe(BaseModel):
    size: Annotated[Decimal, Ref("sizes")]


class TestDataThatDoesNotFit:
    def test_a_number_that_is_too_large(self, tmp_path: Path) -> None:
        (tmp_path / "skills.yaml").write_text(
            "- id: x\n  started: 2026-01-02\n  size: 1" + "0" * 30
        )
        store = Store(
            projects=Collection(Project, "skills.yaml", root=tmp_path, key="id"),
            skills=Collection(Skill, "skills.yaml", root=tmp_path, key="id"),
        )
        with pytest.raises(SqliteError, match="can't write the database"):
            store.load().to_sqlite(tmp_path / "a.db")
        assert not (tmp_path / "a.db").exists()

    def test_equal_keys_that_are_written_in_two_ways(self, tmp_path: Path) -> None:
        (tmp_path / "sizes.yaml").write_text('- size: "40.0"\n')
        (tmp_path / "shoes.yaml").write_text('- size: "40"\n')
        store = Store(
            sizes=Collection(Size, "sizes.yaml", root=tmp_path, key="size"),
            shoes=Collection(Shoe, "shoes.yaml", root=tmp_path),
        )
        with pytest.raises(SqliteError, match="shoes refers to a missing row in sizes"):
            store.load().to_sqlite(tmp_path / "a.db")
