"""The history of records in Git, as `fiche log` and `fiche sqlite --with-history` show it."""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
from contextlib import closing
from dataclasses import dataclass, field
from itertools import count
from typing import TYPE_CHECKING, Any

import pytest

from fiche.__main__ import main

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

MODELS = """
from typing import Annotated
from pydantic import SecretStr
from fiche import Key, Record, Store, slug

store = Store("data")

@store.collection("projects/**/*.*")
class Project(Record):
    id: Annotated[str, Key(slug("name"))]
    name: str
    size: int = 0
    token: SecretStr | None = None

@store.collection("notes.txt")
class Note(Record):
    text: str
"""


@dataclass
class Repo:
    """A repository where each commit is made a day after the one before it."""

    path: Path
    days: Iterator[int] = field(default_factory=lambda: count(1))

    def git(self, *args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=self.path, check=True, capture_output=True, encoding="utf-8"
        ).stdout

    def write(self, name: str, text: str) -> None:
        path = self.path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def commit(self, command: str = "commit", *args: str) -> str:
        """Commit everything, and return how `fiche log` shows the commit."""
        date = f"2026-01-{next(self.days):02}"
        self.git("add", "-A")
        subprocess.run(
            ["git", command, "-qm", "x", *args],
            cwd=self.path,
            check=True,
            env={**os.environ, "GIT_COMMITTER_DATE": f"{date}T12:00:00+00:00"},
        )
        return f"{date}  {self.git('log', '-1', '--format=%h').strip()}"

    def save(self, text: str, name: str = "data/projects/a.yaml") -> str:
        self.write(name, text)
        return self.commit()


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Repo:
    monkeypatch.chdir(tmp_path)
    repo = Repo(tmp_path)
    repo.git("init", "-q", "-b", "main")
    repo.git("config", "user.name", "Test")
    repo.git("config", "user.email", "test@example.com")
    repo.write("models.py", MODELS)
    repo.write("pyproject.toml", '[tool.fiche]\nstore = "models.py"\n')
    return repo


@dataclass
class Printed:
    """What `fiche log` prints about a record."""

    capsys: pytest.CaptureFixture[str]

    def log(self, key: str, name: str = "projects") -> list[str]:
        assert main(["log", name, key]) == 0
        return self.capsys.readouterr().out.splitlines()

    def error(self, key: str, name: str = "projects") -> str:
        assert main(["log", name, key]) == 1
        return self.capsys.readouterr().err


@pytest.fixture
def printed(capsys: pytest.CaptureFixture[str]) -> Printed:
    return Printed(capsys)


class TestWhatHappenedToARecord:
    def test_shows_when_it_was_added_changed_and_removed(
        self, repo: Repo, printed: Printed
    ) -> None:
        added = repo.save("- {id: one, name: One}\n- {id: two, name: Two}\n")
        changed = repo.save("- {id: one, name: Uno, size: 5}\n- {id: two, name: Two}\n")
        removed = repo.save("- {id: two, name: Two}\n")
        assert printed.log("one") == [
            f"{removed}  removed",
            f"{changed}  name: One -> Uno",
            " " * len(changed) + "  size: 0 -> 5",
            f"{added}  added",
        ]
        assert printed.log("two") == [f"{added}  added"]

    def test_moving_or_sorting_it_is_not_a_change(self, repo: Repo, printed: Printed) -> None:
        added = repo.save("- {id: one, name: One}\n- {id: two, name: Two}\n")
        repo.save("- {id: two, name: Two}\n- {id: one, name: One}\n")
        repo.write("data/projects/a.yaml", "- {id: two, name: Two}\n")
        repo.save("- {id: one, name: One}\n", "data/projects/deeper/b.yaml")
        repo.git("mv", "data/projects/deeper/b.yaml", "data/projects/c.yaml")
        repo.commit()
        assert printed.log("one") == [f"{added}  added"]

    def test_another_way_to_write_a_value_is_not_a_change(
        self, repo: Repo, printed: Printed
    ) -> None:
        added = repo.save("- {id: one, name: One, size: 5}\n")
        repo.save('- {id: one, name: One, size: "5"}\n')
        assert printed.log("one") == [f"{added}  added"]

    def test_goes_on_under_the_id_that_it_had_before(self, repo: Repo, printed: Printed) -> None:
        added = repo.save("- {id: one, name: One}\n- {id: two, name: Two}\n")
        renamed = repo.save("- {id: uno, name: One}\n- {id: two, name: Two}\n")
        assert printed.log("uno") == [f"{renamed}  renamed from one", f"{added}  added"]
        assert printed.log("one") == [f"{renamed}  renamed to uno", f"{added}  added"]

    def test_a_merged_branch_is_one_change(self, repo: Repo, printed: Printed) -> None:
        added = repo.save("- {id: one, name: One}\n")
        repo.git("checkout", "-qb", "branch")
        repo.save("- {id: one, name: Eins}\n")
        repo.save("- {id: one, name: Uno}\n")
        repo.git("checkout", "-q", "main")
        repo.save("- {id: two, name: Two}\n", "data/projects/b.yaml")
        merged = repo.commit("merge", "branch")
        assert printed.log("one") == [f"{merged}  name: One -> Uno", f"{added}  added"]


class TestOldVersions:
    def test_do_not_have_to_fit_the_model_of_today(self, repo: Repo, printed: Printed) -> None:
        added = repo.save("- {id: 1, title: One}\n")
        changed = repo.save("- {id: 1, name: One}\n")
        repo.save('- {id: "1", name: One}\n')
        assert printed.log("1") == [
            f"{changed}  title: One -> (none)",
            " " * len(changed) + "  name: (none) -> One",
            f"{added}  added",
        ]

    def test_a_record_without_an_id_is_left_out(self, repo: Repo, printed: Printed) -> None:
        repo.save("- {name: One}\n- just text\n")
        added = repo.save("- {id: one, name: One}\n")
        assert printed.log("one") == [f"{added}  added"]

    def test_a_broken_file_does_not_remove_its_records(
        self, repo: Repo, capsys: pytest.CaptureFixture[str]
    ) -> None:
        added = repo.save("- {id: one, name: One}\n")
        repo.save("- {id: one")
        repo.save("- {id: [")
        changed = repo.save("- {id: one, name: Uno}\n")
        assert main(["log", "projects", "one"]) == 0
        out, err = capsys.readouterr()
        assert out.splitlines() == [f"{changed}  name: One -> Uno", f"{added}  added"]
        assert err.startswith(
            "left out a version of a file that can't be read: data/projects/a.yaml in"
        )
        assert err.endswith("(and 1 more like it)\n")

    def test_says_which_file_it_was_in_before_the_collection_changed(
        self, repo: Repo, capsys: pytest.CaptureFixture[str]
    ) -> None:
        repo.write("data/broken.json", "{")
        repo.write("data/other.json", "[]")
        repo.save("id,name\none,One\n", "data/old.csv")
        for name in ("old.csv", "broken.json", "other.json"):
            (repo.path / "data" / name).unlink()
        added = repo.save("- {id: one, name: One}\n")
        assert main(["log", "projects", "one"]) == 0
        out, err = capsys.readouterr()
        assert out == f"{added}  added\n"
        assert err == (
            "before that commit, it was in data/old.csv. See `git log -- data/old.csv`\n"
        )

    def test_encrypted_files_are_read_as_on_disk(self, repo: Repo, printed: Printed) -> None:
        swap = "tr a-z n-za-m"  # turns text into other text, and back
        repo.git("config", "filter.secret.clean", swap)
        repo.git("config", "filter.secret.smudge", swap)
        repo.write(".gitattributes", "*.yaml filter=secret\n")
        added = repo.save("- {id: one, name: first}\n")
        changed = repo.save("- {id: one, name: second one}\n")
        assert "svefg" in repo.git("show", "HEAD~1:data/projects/a.yaml")
        assert printed.log("one") == [f"{changed}  name: first -> second one", f"{added}  added"]


class TestWithoutAnAnswer:
    def test_a_record_that_was_never_committed(self, repo: Repo, printed: Printed) -> None:
        repo.save("- {id: one, name: One}\n")
        repo.write("data/projects/a.yaml", "- {id: two, name: Two}\n")
        assert printed.error("two") == "no commit has a record 'two' in projects\n"

    def test_a_collection_without_a_key(self, repo: Repo, printed: Printed) -> None:
        repo.save("Hello\n", "data/notes.txt")
        assert "notes has no key" in printed.error("Hello", "notes")

    def test_a_copy_with_only_the_latest_commits(
        self, repo: Repo, printed: Printed, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        repo.save("- {id: one, name: One}\n")
        repo.save("- {id: one, name: Uno}\n")
        repo.git("clone", "-q", "--depth=1", repo.path.as_uri(), "copy")
        monkeypatch.chdir(repo.path / "copy")
        assert "git fetch --unshallow" in printed.error("one")


ON_A_DATE = """
    SELECT key, data FROM projects_history
    WHERE valid_from <= :date AND (valid_to > :date OR valid_to IS NULL) ORDER BY key
"""


def export(*, date: str) -> dict[str, dict[str, Any]]:
    """Make the database, and return the projects as they were on a date."""
    assert main(["sqlite", "data.db", "--with-history"]) == 0
    with closing(sqlite3.connect("data.db")) as database:
        return {key: json.loads(data) for key, data in database.execute(ON_A_DATE, {"date": date})}


class TestTimeTravelInTheDatabase:
    @pytest.fixture(autouse=True)
    def _notes(self, repo: Repo) -> None:
        repo.write("data/notes.txt", "Hello\n")  # a collection without a key has no history

    @pytest.mark.parametrize(
        ("date", "names"),
        [
            pytest.param("2026-01-01", {}, id="before the first commit"),
            pytest.param("2026-01-02", {"one": "One", "two": "Two"}, id="after it was added"),
            pytest.param("2026-01-03", {"one": "Uno", "two": "Two"}, id="after a change"),
            pytest.param("2026-01-04", {"two": "Two"}, id="after it was removed"),
        ],
    )
    def test_shows_the_records_of_a_date(
        self, repo: Repo, date: str, names: dict[str, str]
    ) -> None:
        repo.save("- {id: one, name: One}\n- {id: two, name: Two}\n")
        repo.save("- {id: one, name: Uno}\n- {id: two, name: Two}\n")
        repo.save("- {id: two, name: Two}\n")
        assert {key: data["name"] for key, data in export(date=date).items()} == names

    def test_a_version_names_its_commit(self, repo: Repo) -> None:
        repo.save("- {id: one, name: One}\n")
        commit = repo.git("rev-parse", "HEAD").strip()
        repo.save('- {id: "one", name: "One"}\n- {id: two, name: Two}\n')
        export(date="2026-01-03")
        with closing(sqlite3.connect("data.db")) as database:
            sql = "SELECT * FROM projects_history WHERE key = 'one'"
            assert database.execute(sql).fetchall() == [
                ("one", "2026-01-01 12:00:00", None, commit, '{"id": "one", "name": "One"}')
            ]

    def test_another_way_to_write_a_value_makes_no_new_version(self, repo: Repo) -> None:
        repo.save("- {id: one, name: One, size: 5}\n")
        repo.save('- {id: one, name: One, size: "5"}\n')
        export(date="2026-01-03")
        with closing(sqlite3.connect("data.db")) as database:
            assert database.execute("SELECT count(*) FROM projects_history").fetchone() == (1,)

    def test_an_old_record_keeps_the_fields_that_it_had(self, repo: Repo) -> None:
        repo.save('- {id: one, title: One, size: "5", token: hush}\n')
        repo.save("- {id: one, name: One, token: 12345}\n")
        repo.save("- {id: one, name: One, token: hush}\n")
        assert export(date="2026-01-02") == {
            "one": {"id": "one", "title": "One", "size": 5, "token": "**********"}
        }
        assert export(date="2026-01-03")["one"]["token"] == "**********"
        assert export(date="2026-01-04")["one"]["token"] == "**********"

    def test_a_clock_that_was_behind_leaves_no_gap(self, repo: Repo) -> None:
        repo.days = iter([5, 3, 9])
        repo.save("- {id: one, name: One}\n")
        repo.save("- {id: one, name: Uno}\n")
        repo.save("- {id: one, name: Eins}\n")
        assert export(date="2026-01-04") == {}
        assert export(date="2026-01-06")["one"]["name"] == "Uno"

    def test_says_what_it_left_out(self, repo: Repo, capsys: pytest.CaptureFixture[str]) -> None:
        repo.save("- {id: one")
        repo.save("- {id: one, name: One}\n")
        assert list(export(date="2026-01-03")) == ["one"]
        assert "can't be read: data/projects/a.yaml in" in capsys.readouterr().err
