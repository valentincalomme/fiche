"""Git encrypts some files, but never the commit message."""

import subprocess
from pathlib import Path

import pytest

from fiche import Record, Store
from fiche._changes import commit, describe, find_changes

ANN = "- {id: ann, phone: 06-11}\n"
BOB = "- {id: bob, phone: 06-22}\n"
# Turns letters around and back. Git runs it with sh, also on Windows.
SCRAMBLE = "tr A-Za-z N-ZA-Mn-za-m"


def git(repo: Path, *args: str) -> str:
    done = subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True)
    return done.stdout


@pytest.fixture
def store(tmp_path: Path) -> Store:
    """People in a public and a private file. Ann is private, and Bob isn't."""
    git(tmp_path, "init", "-q")
    for name, value in {
        "user.name": "Test",
        "user.email": "test@example.com",
        "filter.scramble.clean": SCRAMBLE,
        "filter.scramble.smudge": SCRAMBLE,
    }.items():
        git(tmp_path, "config", name, value)
    (tmp_path / ".gitattributes").write_text("private.yaml filter=scramble\n")
    (tmp_path / "private.yaml").write_text(ANN)
    (tmp_path / "public.yaml").write_text(BOB)
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-qm", "start")

    store = Store(tmp_path)

    @store.collection("*.yaml", name="people", key="id")
    class Person(Record):
        id: str
        phone: str

    return store


def test_a_commit_only_counts_records_in_an_encrypted_file(store: Store) -> None:
    changed = "- {id: ann, phone: 06-99}\n- {id: eve, phone: 06-33}\n"
    (store.path / "private.yaml").write_text(changed)
    expected = "Update people: 1 added, 1 changed\n\npeople:\n1 added, 1 changed in encrypted files"
    assert describe(find_changes(store)) == expected
    commit(store)
    assert git(store.path, "log", "-1", "--format=%B").strip() == expected
    assert "naa" in git(store.path, "cat-file", "-p", "HEAD:private.yaml"), "it isn't encrypted"


@pytest.mark.parametrize(
    ("text", "count"),
    [
        pytest.param("- {id: ann, phone: 06-99}\n", "1 changed", id="changed"),
        pytest.param(ANN + "- {id: eve, phone: 06-33}\n", "1 added", id="added"),
        pytest.param("[]\n", "1 removed", id="removed"),
        pytest.param("- {id: anna, phone: 06-11}\n", "1 renamed", id="renamed"),
    ],
)
def test_the_summary_has_no_name_for_a_single_record(store: Store, text: str, count: str) -> None:
    (store.path / "private.yaml").write_text(text)
    assert describe(find_changes(store)) == (
        f"Update people: {count}\n\npeople:\n{count} in encrypted files"
    )


def test_records_in_other_files_are_still_shown(store: Store) -> None:
    (store.path / "private.yaml").write_text("- {id: ann, phone: 06-99}\n")
    (store.path / "public.yaml").write_text("- {id: bob, phone: 06-88}\n")
    assert describe(find_changes(store)) == (
        "Update people: 2 changed\n\n"
        "people:\n~ bob\n    phone: 06-22 -> 06-88\n1 changed in encrypted files"
    )


def test_a_record_that_moves_to_a_public_file_keeps_its_old_values_private(store: Store) -> None:
    (store.path / "private.yaml").write_text("[]\n")
    (store.path / "public.yaml").write_text(BOB + "- {id: ann, phone: 06-99}\n")
    assert describe(find_changes(store)).endswith("\n1 changed in encrypted files")


def test_a_file_that_is_no_longer_encrypted_keeps_its_old_values_private(store: Store) -> None:
    (store.path / ".gitattributes").write_text("")
    (store.path / "private.yaml").write_text("- {id: ann, phone: 06-99}\n")
    assert describe(find_changes(store)).endswith("\n1 changed in encrypted files")


def test_large_file_storage_is_not_encryption(store: Store) -> None:
    git(store.path, "config", "filter.lfs.clean", "cat")
    git(store.path, "config", "filter.lfs.smudge", "cat")
    (store.path / ".gitattributes").write_text(
        "private.yaml filter=scramble\npublic.yaml filter=lfs\n"
    )
    (store.path / "public.yaml").write_text("- {id: bob, phone: 06-88}\n")
    assert "phone: 06-22 -> 06-88" in describe(find_changes(store))
