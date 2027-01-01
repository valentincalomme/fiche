"""What agents are told: a skill for the data of a project, and a guide to fiche itself."""

import re
import shlex
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import BaseModel, Field

from fiche import Collection
from fiche.__main__ import main
from fiche._skill import GUIDE

SHARED = ".agents/skills/edit-data-files/SKILL.md"
CLAUDE = ".claude/skills/edit-data-files/SKILL.md"
MODELS = """
from fiche import Key, Record, Store, Unique, content_hash
from typing import Annotated
prod = Store("prod")
@prod.collection("links/*.yaml", new_records="links/{id}.yaml")
class Link(Record):
    id: Annotated[str, Key(content_hash("url"))]
    url: Annotated[str, Unique()]
"""


class Skill(BaseModel, extra="forbid"):
    """The rules of the format, from https://agentskills.io/specification."""

    name: str = Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=64)
    description: str = Field(min_length=1, max_length=1024)


def assert_valid(path: Path) -> None:
    [skill] = Collection(Skill, path.name, root=path.parent).load()
    assert skill.name == path.parent.name


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    (tmp_path / "models.py").write_text(MODELS, encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text(
        '[tool.fiche]\nstore = "models.py"\n', encoding="utf-8"
    )
    for store in ("prod", "dev"):
        (tmp_path / store / "links").mkdir(parents=True)
        (tmp_path / store / "links/a.yaml").write_text("id: a\nurl: x.org\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def add_a_second_store(project: Path) -> None:
    (project / "models.py").write_text(MODELS + 'dev = prod.at("dev")\n', encoding="utf-8")


class TestTheSkillOfAProject:
    @pytest.mark.usefixtures("project")
    def test_is_the_same_valid_skill_for_every_agent(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert main(["skill"]) == 0
        assert capsys.readouterr().out.splitlines() == [SHARED, CLAUDE]
        assert_valid(Path(SHARED))
        assert Path(SHARED).read_text(encoding="utf-8") == Path(CLAUDE).read_text(encoding="utf-8")

    def test_names_the_rules_of_a_collection(self, project: Path) -> None:
        with (project / "models.py").open("a", encoding="utf-8") as file:
            file.write("@prod.collection('a.toml', at='items', unique=True)\n")
            file.write("class Item(Record): name: str\n")
        main(["skill"])
        text = Path(SHARED).read_text(encoding="utf-8")
        assert (
            "| links | `prod/links/*.yaml` | `Link` in `models.py` | `id` is the ID, generated if "
            "left out; no repeated `url`; new records go in `prod/links/{id}.yaml` |"
        ) in text
        assert "no repeated records; records are under `items`" in text

    @pytest.mark.usefixtures("project")
    def test_uses_uv_if_the_project_does(self) -> None:
        Path("uv.lock").touch()
        main(["skill"])
        assert "Run `uv run fiche check --fix`" in Path(SHARED).read_text(encoding="utf-8")

    @pytest.mark.usefixtures("project")
    def test_never_replaces_a_skill_of_your_own(self, capsys: pytest.CaptureFixture[str]) -> None:
        main(["skill"])
        Path(CLAUDE).write_text("mine", encoding="utf-8")
        assert main(["skill"]) == 1
        assert Path(CLAUDE).read_text(encoding="utf-8") == "mine"
        assert f"{CLAUDE} was not written by this command" in capsys.readouterr().err

    @pytest.mark.parametrize("linked", [".claude", ".claude/skills/edit-data-files", CLAUDE])
    def test_never_writes_through_a_link_to_another_place(
        self, project: Path, linked: str, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """The link can go to the skill of another project, which would then have the wrong data."""
        main(["skill"])
        elsewhere = project.parent / f"{project.name}-elsewhere"
        Path(linked).rename(elsewhere)
        Path(linked).symlink_to(elsewhere, target_is_directory=elsewhere.is_dir())
        Path("uv.lock").touch()  # changes what the skill says
        before = Path(CLAUDE).read_text(encoding="utf-8")
        capsys.readouterr()
        assert main(["skill"]) == 1
        assert capsys.readouterr().err == (
            f"{linked} is a link to another place, so nothing was changed\n"
        )
        for path in (CLAUDE, SHARED):
            assert Path(path).read_text(encoding="utf-8") == before

    @pytest.mark.usefixtures("project")
    def test_one_folder_can_link_to_the_other(self) -> None:
        Path(".claude").mkdir()
        Path(".agents/skills").mkdir(parents=True)
        Path(".claude/skills").symlink_to(Path("../.agents/skills"), target_is_directory=True)
        assert main(["skill"]) == 0
        assert Path(".claude/skills").is_symlink()
        assert Path(CLAUDE).samefile(SHARED)
        assert main(["skill", "--check"]) == 0


class TestTheCommandsInTheSkill:
    """An agent copies them, so they have to work as they are written."""

    def test_need_no_store_if_the_project_names_its_only_one(self, project: Path) -> None:
        main(["skill"])
        assert "--store" not in Path(SHARED).read_text(encoding="utf-8")
        self.run_the_rename(project, option="")

    def test_repeat_the_store_that_was_passed(self, project: Path) -> None:
        (project / "pyproject.toml").unlink()
        main(["skill", "--store", "models.py"])
        text = Path(SHARED).read_text(encoding="utf-8")
        assert "Run `fiche check --store models.py --fix`" in text
        assert "run `fiche skill --store models.py` to update" in text
        self.run_the_rename(project, option="--store models.py")

    def test_say_which_of_several_stores(self, project: Path) -> None:
        """Without it, every command except check stops, because it could change prod."""
        add_a_second_store(project)
        assert main(["skill"]) == 0
        text = Path(SHARED).read_text(encoding="utf-8")
        for name in ("prod", "dev"):
            assert f"| links | `--store models.py:{name}` | `{name}/links/*.yaml` |" in text
        assert "`fiche check` covers all of them" in text
        self.run_the_rename(project, option="--store STORE", means="--store models.py:dev")
        assert (project / "dev/links/b.yaml").exists()
        assert (project / "prod/links/a.yaml").exists()

    @staticmethod
    def run_the_rename(project: Path, *, option: str, means: str | None = None) -> None:
        [command] = re.findall(r"`fiche (rename [^`]+)`", Path(SHARED).read_text(encoding="utf-8"))
        assert command == f"rename COLLECTION OLD NEW --yes {option}".rstrip()
        for word, value in {"COLLECTION": "links", "OLD": "a", "NEW": "b"}.items():
            command = command.replace(word, value)
        assert main(shlex.split(command.replace(option, means or option))) == 0
        assert list(project.glob("*/links/b.yaml"))

    @pytest.mark.usefixtures("project")
    def test_all_run(self) -> None:
        main(["skill"])
        Path("prod/links/c.yaml").write_text("id: c\nurl: c.org\n", encoding="utf-8")
        subprocess.run(["git", "init", "-q"], check=True)
        for name, value in {"user.name": "Test", "user.email": "test@example.com"}.items():
            subprocess.run(["git", "config", name, value], check=True)
        subprocess.run(["git", "add", "-A"], check=True)
        subprocess.run(["git", "commit", "-qm", "start"], check=True)
        values = {
            "COLLECTION": "links",
            "OLD": "a",
            "NEW": "b",
            "ID": "b",
            "FIELD=VALUE": "url=y.org",
            "WHY": "moved",
        }
        told = re.findall(r"`fiche ([^`]+)`", Path(SHARED).read_text(encoding="utf-8"))
        # `edit` is there as what not to run, and --help exits
        commands = [c for c in dict.fromkeys(told) if c not in ("edit", "--help")]
        # Only what is committed has a history
        commands.sort(key=lambda command: command.startswith("log"))
        names = " ".join(sorted({command.split()[0] for command in commands}))
        assert names == "add check commit delete log rename set skill"
        for command in commands:
            words = [values.get(word, word) for word in shlex.split(command)]
            if words[0] == "set":
                words[-1] = "url=z.org"  # y.org is in the record that was added
            assert main(words) == 0, command


class TestSkillCheck:
    """`fiche skill --check` is for a hook, since a changed model makes the skill old."""

    @pytest.mark.usefixtures("project")
    def test_lists_what_is_missing_and_writes_nothing(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert main(["skill", "--check"]) == 1
        assert capsys.readouterr().out.splitlines() == [
            f"{SHARED}: out of date",
            f"{CLAUDE}: out of date",
            "run `fiche skill` to update",
        ]
        assert not Path(SHARED).exists()

    @pytest.mark.usefixtures("project")
    def test_passes_after_writing(self, capsys: pytest.CaptureFixture[str]) -> None:
        main(["skill"])
        capsys.readouterr()
        assert main(["skill", "--check"]) == 0
        assert main(["skill"]) == 0
        assert capsys.readouterr().out == "up to date\nup to date\n"

    def test_finds_a_store_that_was_added_later(self, project: Path) -> None:
        main(["skill"])
        add_a_second_store(project)
        assert main(["skill", "--check"]) == 1


class TestTheGuideInThePackage:
    def test_is_a_valid_skill(self) -> None:
        assert_valid(GUIDE)

    def test_is_named_by_help(self, capsys: pytest.CaptureFixture[str]) -> None:
        with pytest.raises(SystemExit):
            main(["--help"])
        *_, skill, last = capsys.readouterr().out.splitlines()
        assert skill.endswith("fiche skill")
        assert Path(last.removeprefix("guide for AI agents: ")).samefile(GUIDE)

    def test_its_example_works_from_start_to_end(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        guide = GUIDE.read_text(encoding="utf-8")
        blocks = re.findall(r"^```\w+\n(.*?)^```$", guide, re.MULTILINE | re.DOTALL)
        model, settings, skills, use = blocks
        monkeypatch.chdir(tmp_path)
        Path("data").mkdir()
        Path("data.py").write_text(model, encoding="utf-8")
        Path("pyproject.toml").write_text(settings, encoding="utf-8")
        Path("data/skills.yaml").write_text(skills, encoding="utf-8")
        [command] = re.findall(r"`fiche (add [^`]+)`", guide)
        assert main(shlex.split(command)) == 0
        assert main(["check"]) == 0
        # In a process of its own, because the tests of the documentation have a data.py too
        code = f"{use}\nassert active == [site]"
        subprocess.run([sys.executable, "-c", code], check=True)

    def test_links_to_pages_that_exist(self) -> None:
        links = re.findall(r"github\.io/fiche/([\w/-]+)/\)", GUIDE.read_text(encoding="utf-8"))
        assert links
        docs = Path(__file__).parent.parent / "docs"
        assert [link for link in links if not (docs / f"{link}.md").exists()] == []
