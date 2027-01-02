import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Annotated

import pytest

from fiche import Collection, CollectionError, Git, Key, Record, Ref, RemoteError, Store
from fiche.__main__ import main

BLOG = """
from typing import Annotated
from fiche import Collection, Git, Key, Record, Ref, Store, slug

class Tag(Record):
    id: Annotated[str, Key(slug("name"))]
    name: str

own = Store("data", tags=Collection(Tag, "tags.yaml", root=Git({tags!r})))
theirs = Store(Git({blog!r}, "data"))

@own.collection("posts.yaml", sort="title")
class Post(Record):
    id: Annotated[str, Key()]
    title: str
    tags: Annotated[list[str], Ref("tags")] = []

@theirs.collection("posts.yaml", sort="title", populate_defaults=True)
class TheirPost(Record):
    id: Annotated[str, Key()]
    title: str
    draft: bool = False
"""
UNSORTED = "- {id: b, title: B}\n- {id: a, title: A}\n"


def git(repo: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-c", "commit.gpgSign=false", *args], cwd=repo, check=True, capture_output=True
    )
    return done.stdout.decode().strip()


def commit(repo: Path, files: dict[str, str]) -> str:
    """Make the repository if it isn't there, and return the ID of the new commit."""
    if not repo.exists():
        repo.mkdir()
        git(repo, "init", "--quiet", "--initial-branch=main")
    for name, text in files.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(text)
    git(repo, "add", "--all")
    git(repo, "commit", "--quiet", "--message=Change")
    return git(repo, "rev-parse", "HEAD")


def titles(place: Git) -> list[str]:
    class Post(Record):
        id: str
        title: str

    return [post.title for post in Collection(Post, "posts.yaml", root=place).load()]


@pytest.fixture(autouse=True)
def cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "cache"))
    for who in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{who}_NAME", "Ann")
        monkeypatch.setenv(f"GIT_{who}_EMAIL", "ann@example.com")
    return tmp_path / "cache/fiche/remote"


@pytest.fixture
def blog(tmp_path: Path) -> Path:
    """Another repository, with an old version and a newer one."""
    repo = tmp_path / "blog"
    commit(repo, {"data/posts.yaml": "- {id: a, title: Old}\n", "photo.jpg": "large"})
    git(repo, "tag", "v1")
    commit(repo, {"data/posts.yaml": "- {id: a, title: New}\n"})
    return repo


@pytest.fixture
def project(tmp_path: Path, blog: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A blog with posts of its own, tags from one repository and posts from another."""
    commit(tmp_path / "tags", {"tags.yaml": "- {id: python, name: Python}\n"})
    commit(blog, {"data/posts.yaml": UNSORTED})
    code = BLOG.format(tags=str(tmp_path / "tags"), blog=str(blog))
    repo = tmp_path / "project"
    commit(
        repo,
        {
            "blog.py": code,
            "pyproject.toml": '[tool.fiche]\nstore = "blog.py"\n',
            "data/posts.yaml": "- {id: mine, title: Mine, tags: [python]}\n",
        },
    )
    monkeypatch.chdir(repo)
    return repo


class TestChoosingAVersion:
    def test_reads_the_latest_data_without_one(self, blog: Path) -> None:
        assert titles(Git(str(blog), "data")) == ["New"]
        commit(blog, {"data/posts.yaml": "- {id: a, title: Newer}\n"})
        assert titles(Git(str(blog), "data")) == ["Newer"]

    def test_a_branch_has_its_own_latest_data(self, blog: Path) -> None:
        git(blog, "switch", "--quiet", "--create", "drafts/next")
        commit(blog, {"data/posts.yaml": "- {id: a, title: Draft}\n"})
        git(blog, "switch", "--quiet", "main")
        assert titles(Git(str(blog), "data", branch="drafts/next")) == ["Draft"]
        assert titles(Git(str(blog), "data")) == ["New"]

    def test_a_tag_or_commit_always_has_the_same_data(self, blog: Path) -> None:
        old = git(blog, "rev-parse", "v1")
        assert titles(Git(str(blog), "data", tag="v1")) == ["Old"]
        assert titles(Git(str(blog), "data", rev=old)) == ["Old"]

    def test_a_program_sees_one_version_of_the_latest_data(self, blog: Path) -> None:
        """Otherwise, two collections of a store could come from different commits."""
        place = Git(str(blog), "data")
        assert titles(place) == ["New"]
        commit(blog, {"data/posts.yaml": "- {id: a, title: Newer}\n"})
        assert titles(place) == ["New"]

    def test_only_one_can_be_chosen(self) -> None:
        with pytest.raises(TypeError, match="choose one of branch, tag and rev"):
            Git("https://example.com/blog", branch="main", tag="v1")

    def test_a_short_commit_id_is_refused(self) -> None:
        """Git can't download by one, and its own message doesn't explain that."""
        with pytest.raises(ValueError, match="full ID of a commit, not '5bab515'"):
            Git("https://example.com/blog", rev="5bab515")


class TestTheCache:
    def test_a_fixed_version_works_without_the_other_repository(self, blog: Path) -> None:
        assert titles(Git(str(blog), "data", tag="v1")) == ["Old"]
        git(blog, "tag", "--delete", "v1")
        assert titles(Git(str(blog), "data", tag="v1")) == ["Old"]

    def test_the_same_commit_is_downloaded_once(self, blog: Path, cache: Path) -> None:
        first, second = Git(str(blog), "data").path, Git(str(blog), "data").path
        assert first == second
        assert len(list(cache.iterdir())) == 1

    def test_only_has_the_folder_that_was_asked_for(self, blog: Path, cache: Path) -> None:
        assert titles(Git(str(blog), "data")) == ["New"]
        assert [p.name for p in cache.rglob("*") if p.is_file()] == ["posts.yaml"]

    def test_forgets_what_was_not_used_for_a_month(self, blog: Path, cache: Path) -> None:
        old = Git(str(blog), "data", tag="v1").path
        used = Git(str(blog), "data", branch="main").path
        long_ago = time.time() - 31 * 24 * 60 * 60
        for folder in cache.iterdir():
            os.utime(folder, (long_ago, long_ago))
        assert titles(Git(str(blog), "data", branch="main")) == ["New"]
        commit(blog, {"data/posts.yaml": "- {id: a, title: Newer}\n"})
        assert titles(Git(str(blog), "data")) == ["Newer"]
        assert used.exists(), "it was used again"
        assert not old.exists()

    def test_two_programs_can_download_at_the_same_time(
        self, blog: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        slow = Git(str(blog), "data")
        run = Git._run

        def run_after_another(place: Git, args: list[str]) -> str:
            if place is slow and "checkout" in args:
                assert titles(Git(str(blog), "data")) == ["New"]
            return run(place, args)

        monkeypatch.setattr(Git, "_run", run_after_another)
        assert titles(slow) == ["New"]


class TestReadingSafely:
    def test_works_inside_a_git_hook(self, blog: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """A hook says which repository it is for, which must not become the one that is used."""
        monkeypatch.setenv("GIT_DIR", "/somewhere/else")
        monkeypatch.setenv("GIT_INDEX_FILE", "/somewhere/else/index")
        assert titles(Git(str(blog), "data")) == ["New"]

    @pytest.mark.skipif(os.name == "nt", reason="links need special rights on Windows")
    def test_a_link_does_not_reach_files_on_this_computer(self, blog: Path, tmp_path: Path) -> None:
        secret = tmp_path / "secret.yaml"
        secret.write_text("- {id: a, title: Secret}\n")
        (blog / "data/posts.yaml").unlink()
        (blog / "data/posts.yaml").symlink_to(secret)
        commit(blog, {})
        with pytest.raises(CollectionError):
            titles(Git(str(blog), "data"))

    def test_a_password_in_the_address_is_never_shown(self) -> None:
        place = Git("https://ann:secret@localhost:1/blog.git", tag="v1")
        with pytest.raises(RemoteError, match="can't read https://localhost:1/blog") as raised:
            titles(place)
        assert "secret" not in str(raised.value)


class TestMessages:
    @pytest.mark.parametrize(
        "url",
        [
            "https://github.com/ann/blog",
            "https://github.com/ann/blog.git",
            "https://ann:secret@github.com/ann/blog/",
            "ssh://git@github.com/ann/blog.git",
            "git@github.com:ann/blog.git",
        ],
    )
    def test_a_path_starts_with_the_repository_and_version(
        self, url: str, blog: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
        monkeypatch.setenv("GIT_CONFIG_KEY_0", f"url.{blog.as_posix()}.insteadOf")
        monkeypatch.setenv("GIT_CONFIG_VALUE_0", url)
        commit(blog, {"data/posts.yaml": "- {id: a}\n"})
        short = git(blog, "rev-parse", "HEAD")[:7]
        with pytest.raises(CollectionError) as raised:
            titles(Git(url, "data"))
        where = f"github.com/ann/blog@{short}/data/posts.yaml: record 1 (line 1)"
        assert str(raised.value.problems[0]) == f"{where}: title: Field required"

    def test_a_repository_on_this_computer_is_named_after_its_folder(self, blog: Path) -> None:
        commit(blog, {"data/posts.yaml": "- {id: a}\n"})
        with pytest.raises(CollectionError) as raised:
            titles(Git(str(blog), "data", branch="main"))
        short = git(blog, "rev-parse", "HEAD")[:7]
        assert str(raised.value.problems[0]).startswith(f"blog@{short}/data/posts.yaml: ")

    def test_a_missing_branch_folder_or_repository_is_explained(
        self, blog: Path, tmp_path: Path
    ) -> None:
        with pytest.raises(RemoteError, match="has no branch drafts"):
            titles(Git(str(blog), branch="drafts"))
        with pytest.raises(RemoteError, match=r"photo.jpg in .* is a file, name its folder"):
            titles(Git(str(blog), "photo.jpg"))
        with pytest.raises(RemoteError, match="'posts' did not match any file"):
            titles(Git(str(blog), "posts"))
        with pytest.raises(RemoteError, match=r"can't read .*nothing: "):
            titles(Git(str(tmp_path / "nothing")))

    def test_an_empty_repository_is_explained(self, tmp_path: Path) -> None:
        empty = tmp_path / "empty"
        empty.mkdir()
        git(empty, "init", "--quiet")
        with pytest.raises(RemoteError, match="has no commits"):
            titles(Git(str(empty)))


class TestStores:
    def test_the_same_collections_can_come_from_elsewhere(self, blog: Path, tmp_path: Path) -> None:
        store = Store(tmp_path)

        @store.collection("posts.yaml")
        class Post(Record):
            id: str
            title: str

        other = store.at(Git(str(blog), "data"))
        assert [p.title for p in other.load()[Post]] == ["New"]
        assert other.is_remote
        assert other.path.name == "data"
        assert not store.is_remote
        assert not Store().is_remote, "an empty store has no files anywhere"

    def test_nothing_is_downloaded_before_it_is_needed(self) -> None:
        """Commands for your own files would otherwise need a connection."""
        store = Store(Git("https://localhost:1/blog"))

        @store.collection("posts.yaml")
        class Post(Record):
            id: str

        assert list(store.collections) == ["posts"]

    def test_a_record_can_refer_to_one_in_another_repository(self, blog: Path) -> None:
        class Post(Record):
            id: Annotated[str, Key()]
            title: str

        class Comment(Record):
            post: Annotated[str, Ref("posts")]

        (blog / "comments.yaml").write_text("- post: a\n- post: b\n")
        store = Store(
            posts=Collection(Post, "posts.yaml", root=Git(str(blog), "data")),
            comments=Collection(Comment, "comments.yaml", root=blog),
        )
        assert [p.message for p in store.check()] == ["post: 'b' is not in posts"]

    def test_files_elsewhere_may_be_untidy(self, blog: Path) -> None:
        commit(blog, {"data/posts.yaml": UNSORTED})

        class Post(Record):
            id: str
            title: str

        remote = Collection(Post, "posts.yaml", root=Git(str(blog), "data"), sort="title")
        own = Collection(Post, "posts.yaml", root=blog / "data", sort="title")
        assert remote.check() == []
        assert len(own.check()) == 1


class TestCommands:
    @pytest.mark.usefixtures("project")
    def test_check_covers_them(self, capsys: pytest.CaptureFixture[str]) -> None:
        assert main(["check"]) == 0
        assert capsys.readouterr().out == "3 collections, 4 records, no problems\n"

    def test_check_fix_only_changes_your_own(self, project: Path, blog: Path) -> None:
        (project / "data/posts.yaml").write_text(UNSORTED)
        assert main(["check", "--fix"]) == 0
        assert (project / "data/posts.yaml").read_text().startswith("- {id: a")
        place = Git(str(blog), "data").path
        assert (place / "posts.yaml").read_text() == UNSORTED

    @pytest.mark.usefixtures("project")
    def test_a_missing_id_elsewhere_is_not_called_fixable(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        commit(tmp_path / "tags", {"tags.yaml": "- name: Python\n"})
        assert main(["check"]) == 1
        assert "tags.yaml: record 1 (line 1): id: missing\n" in capsys.readouterr().out

    @pytest.mark.usefixtures("project")
    def test_checking_one_file_needs_no_connection_to_other_stores(
        self, blog: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """An editor does this each time you save."""
        blog.rename(blog.with_name("moved"))
        assert main(["check", "data/posts.yaml"]) == 0
        assert capsys.readouterr().out == "1 file, 1 record, no problems\n"

    @pytest.mark.usefixtures("project")
    def test_github_shows_the_problem_without_a_file(
        self, blog: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """The file isn't in the pull request, so the annotation can't be on it."""
        commit(blog, {"data/posts.yaml": "- {id: a}\n"})
        assert main(["check", "--format", "github"]) == 1
        (line,) = capsys.readouterr().out.splitlines()
        assert line.startswith("::error::")
        assert line.endswith("/data/posts.yaml: record 1 (line 1): title: Field required")

    def test_commands_that_change_data_use_your_own_store(
        self, project: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert main(["set", "posts", "mine", "title=Changed"]) == 0
        assert "Changed" in (project / "data/posts.yaml").read_text()
        with pytest.raises(SystemExit):
            main(["set", "posts", "a", "title=Changed", "--store", "blog.py:theirs"])
        message = (
            "`fiche set` needs files of your own, and those of theirs come from somewhere else"
        )
        assert message in capsys.readouterr().err

    @pytest.mark.usefixtures("project")
    def test_a_collection_from_elsewhere_in_your_store_is_not_changed(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        for command in (
            ["set", "tags", "python", "name=Snake"],
            ["add", "tags", "name=Git", "--no-input"],
            ["rename", "tags", "python", "snake", "--yes"],
        ):
            assert main(command) == 1
            assert "comes from somewhere else, so it can only be read" in capsys.readouterr().err

    def test_export_reads_them(self, project: Path) -> None:
        assert main(["export", "site", "--store", "blog.py:theirs", "--with-source"]) == 0
        first = json.loads((project / "site/posts.json").read_text())[0]
        assert first["_source"] == {"file": "posts.yaml", "position": "record 1"}

    def test_commit_is_about_your_own_files(self, project: Path) -> None:
        (project / "data/posts.yaml").write_text("- {id: mine, title: Changed}\n")
        assert main(["commit"]) == 0
        assert "title: Mine -> Changed" in git(project, "log", "-1", "--format=%B")

    @pytest.mark.usefixtures("project")
    def test_the_history_is_elsewhere(self, capsys: pytest.CaptureFixture[str]) -> None:
        assert main(["sqlite", "data.db", "--with-history", "--store", "blog.py:own"]) == 0
        assert "tags has no history here" in capsys.readouterr().err
        assert main(["log", "tags", "python"]) == 1
        assert "tags has no history here" in capsys.readouterr().err

    def test_vscode_and_agents_are_told_what_they_can_change(
        self, project: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert main(["vscode"]) == 0
        assert "tags: skipped, its files come from somewhere else" in capsys.readouterr().out
        assert main(["skill"]) == 0
        skill = (project / ".agents/skills/edit-data-files/SKILL.md").read_text()
        (row,) = (line for line in skill.splitlines() if line.startswith("| tags"))
        assert "can't be changed here" in row
        assert "TheirPost" not in skill

    @pytest.mark.usefixtures("project")
    def test_each_run_looks_for_the_latest_data(self, blog: Path) -> None:
        command = [sys.executable, "-m", "fiche", "check"]
        assert b"4 records" in subprocess.run(command, check=True, capture_output=True).stdout
        commit(blog, {"data/posts.yaml": "- {id: a, title: A}\n"})
        assert b"3 records" in subprocess.run(command, check=True, capture_output=True).stdout
