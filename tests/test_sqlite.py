import sqlite3
from collections.abc import Generator
from contextlib import closing
from datetime import date
from decimal import Decimal
from enum import Enum
from pathlib import Path
from typing import Annotated, Any, Literal

import pytest
from pydantic import BaseModel, Field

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
        "INSERT INTO links VALUES ('u', '')",
        "UPDATE projects SET parent = 'gone'",
        "INSERT INTO projects_skills VALUES ('x', 9, 'gone')",
    ],
)
def test_rules_become_constraints(tmp_path: Path, sql: str) -> None:
    make(tmp_path).load().to_sqlite(tmp_path / "data.db")
    with pytest.raises(sqlite3.IntegrityError):
        query(tmp_path / "data.db", sql)


class Color(Enum):
    RED = "red"
    BLUE = "sailor's blue"


class Grade(Enum):
    GOOD = "good"
    UNKNOWN = None


class Cat(BaseModel):
    kind: Literal["cat"]


class Dog(BaseModel):
    kind: Literal["dog"]


class Toy(BaseModel):
    id: str
    name: str
    owner: Annotated[Cat | Dog, Field(discriminator="kind")]
    maker: str | None = None
    shop: Annotated[str, Field(default=None)]
    extra: Any = None
    status: Literal["new", "used"] = "new"
    grade: Grade = Grade.UNKNOWN
    color: Color | None = None
    sealed: Literal[True] = True
    stars: Annotated[int, Field(ge=1, le=5)] = 3
    weight: Annotated[float, Field(gt=0, lt=2.5)] | None = None
    shift: Annotated[int, Field(ge=10)] | Annotated[int, Field(le=-10)] = 10


class TestRulesOfAField:
    """Code under test can't write what the model would refuse."""

    @pytest.fixture
    def path(self, tmp_path: Path) -> Path:
        (tmp_path / "toys.yaml").write_text("- {id: bear, name: Bear, owner: {kind: cat}}\n")
        store = Store(toys=Collection(Toy, "toys.yaml", root=tmp_path, key="id"))
        store.load().to_sqlite(tmp_path / "toys.db")
        return tmp_path / "toys.db"

    @pytest.mark.parametrize("field", ["id", "name", "owner", "status", "stars"])
    def test_a_required_value_can_not_be_empty(self, path: Path, field: str) -> None:
        message = f"NOT NULL constraint failed: toys.{field}"
        with pytest.raises(sqlite3.IntegrityError, match=message):
            query(path, f"UPDATE toys SET {field} = NULL")

    @pytest.mark.parametrize(
        "field",
        [
            "maker",
            pytest.param("shop", id="only the default is None"),
            pytest.param("extra", id="anything is allowed"),
            pytest.param("grade", id="None is one of the fixed values"),
            pytest.param("color", id="fixed values"),
            pytest.param("weight", id="limits"),
        ],
    )
    def test_an_optional_value_can_be_empty(self, path: Path, field: str) -> None:
        query(path, f"UPDATE toys SET {field} = NULL")

    @pytest.mark.parametrize(
        ("field", "allowed", "refused"),
        [
            pytest.param("status", "'used'", "'lost'", id="Literal"),
            pytest.param("grade", "'good'", "'bad'", id="Enum with None"),
            pytest.param("color", "'sailor''s blue'", "'green'", id="Enum"),
            pytest.param("sealed", "1", "0", id="a boolean"),
            pytest.param("stars", "1", "0", id="ge"),
            pytest.param("stars", "5", "6", id="le"),
            pytest.param("weight", "0.1", "0", id="gt"),
            pytest.param("weight", "2.4", "2.5", id="lt"),
        ],
    )
    def test_only_accepts_what_the_model_does(
        self, path: Path, field: str, allowed: str, refused: str
    ) -> None:
        query(path, f"UPDATE toys SET {field} = {allowed}")
        with pytest.raises(sqlite3.IntegrityError, match=f'CHECK constraint failed: \\("{field}" '):
            query(path, f"UPDATE toys SET {field} = {refused}")

    def test_has_no_limits_when_they_differ_by_kind_of_value(self, path: Path) -> None:
        query(path, "UPDATE toys SET shift = 0")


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


class TestAnOpenDatabase:
    """A test often wants a new database that only exists in memory."""

    @pytest.fixture
    def database(self) -> Generator[sqlite3.Connection]:
        with closing(sqlite3.connect(":memory:")) as database:
            yield database

    def test_gets_the_tables(self, tmp_path: Path, database: sqlite3.Connection) -> None:
        make(tmp_path).load().to_sqlite(database)
        assert database.execute("SELECT id FROM projects").fetchall() == [("x",), ("y",)]
        assert not database.in_transaction, "the tables should be committed"

    def test_can_check_references_and_return_rows_in_its_own_way(
        self, tmp_path: Path, database: sqlite3.Connection
    ) -> None:
        database.execute("PRAGMA foreign_keys = ON")
        database.row_factory = lambda _, row: {"values": row}
        make(tmp_path).load().to_sqlite(database)  # projects come before the skills they refer to
        with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
            database.execute("UPDATE projects SET parent = 'gone'")

    def test_leaves_a_transaction_to_the_one_who_started_it(
        self, tmp_path: Path, database: sqlite3.Connection
    ) -> None:
        database.execute("BEGIN")
        make(tmp_path).load().to_sqlite(database)
        database.rollback()
        assert database.execute("SELECT name FROM sqlite_schema").fetchall() == []

    def test_stays_as_it_was_if_a_table_exists(
        self, tmp_path: Path, database: sqlite3.Connection
    ) -> None:
        database.execute("CREATE TABLE skills (mine)")
        with pytest.raises(SqliteError, match='table "skills" already exists'):
            make(tmp_path).load().to_sqlite(database)
        assert database.execute("SELECT name FROM sqlite_schema").fetchall() == [("skills",)]

    def test_says_when_it_is_full(self, tmp_path: Path, database: sqlite3.Connection) -> None:
        """SQLite can end the transaction itself, and undoing it again would hide the reason."""
        database.execute("PRAGMA max_page_count = 12")
        store = make(tmp_path)
        (tmp_path / "links.csv").write_text(f"url,group\nu,{'long' * 20_000}\n")
        with pytest.raises(SqliteError, match="full"):
            store.load().to_sqlite(database)
        assert database.execute("SELECT name FROM sqlite_schema").fetchall() == []

    def test_is_not_a_path(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        data = make(tmp_path).load()
        monkeypatch.chdir(tmp_path)
        with pytest.raises(SqliteError, match=r"to_sqlite\(sqlite3.connect"):
            data.to_sqlite(":memory:")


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
