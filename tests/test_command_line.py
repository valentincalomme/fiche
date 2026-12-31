"""What the commands print and return when something is wrong, or unusual."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

import fiche
from answers import answer
from fiche.__main__ import main

HEAD = """
from pathlib import Path
from typing import Annotated
from pydantic import BaseModel
from fiche import Collection, Key, Ref, Store, slug

HERE = Path(__file__).parent

"""
MODELS = """
store = Store(HERE)
@store.collection("skills.yaml", sort="id", must_be_referenced=True)
class Skill(BaseModel):
    id: Annotated[str, Key()]

@store.collection("projects/*.yaml")
class Project(BaseModel):
    id: Annotated[str, Key(slug("name"))]
    name: str
    skills: Annotated[list[str], Ref(Skill)] = []
"""


def git(folder: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=folder, check=True, capture_output=True, text=True
    ).stdout


def start_repository(folder: Path) -> None:
    git(folder, "init", "-q")
    git(folder, "config", "user.name", "Test")
    git(folder, "config", "user.email", "test@example.com")
    git(folder, "config", "core.autocrlf", "false")
    git(folder, "add", "-A")
    git(folder, "commit", "-qm", "start")


@pytest.fixture
def site(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    (tmp_path / "models.py").write_text(HEAD + MODELS)
    (tmp_path / "pyproject.toml").write_text('[tool.fiche]\nstore = "models.py"\n')
    (tmp_path / "skills.yaml").write_text("- id: python\n- id: git\n")
    (tmp_path / "projects").mkdir()
    (tmp_path / "projects" / "a.yaml").write_text("- id: a\n  name: A\n  skills: [python]\n")
    (tmp_path / "projects" / "b.yaml").write_text("- id: b\n  name: B\n  skills: [git]\n")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_the_module_runs_as_a_program() -> None:
    done = subprocess.run(
        [sys.executable, "-m", "fiche", "--version"], check=True, capture_output=True, text=True
    )
    assert done.stdout.strip() == fiche.__version__


class TestWrongCalls:
    @pytest.mark.usefixtures("site")
    @pytest.mark.parametrize(
        ("arguments", "message"),
        [
            (["add", "people"], "no collection called people, only skills, projects"),
            (["check", "--dry-run"], "--dry-run goes with --fix"),
            (["check", "skils.yaml"], "no file called skils.yaml"),
            (["check", "--store", "nothing.py"], "nothing.py is not a Python file"),
        ],
    )
    def test_exit_with_2(
        self, arguments: list[str], message: str, capsys: pytest.CaptureFixture[str]
    ) -> None:
        with pytest.raises(SystemExit) as stopped:
            main(arguments)
        assert stopped.value.code == 2
        assert message in capsys.readouterr().err

    @pytest.mark.parametrize(
        ("code", "message"),
        [
            ("", "defines no Store or Collection"),
            (
                "A, B = Collection(Skill, 'a.csv'), Collection(Skill, 'b.csv'); store = Store(a=A)",
                "B is not in the Store",
            ),
        ],
    )
    def test_a_file_without_one_clear_store(
        self, site: Path, code: str, message: str, capsys: pytest.CaptureFixture[str]
    ) -> None:
        (site / "models.py").write_text(f"{HEAD}\nclass Skill(BaseModel): id: str\n{code}")
        with pytest.raises(SystemExit):
            main(["check"])
        assert message in capsys.readouterr().err


class TestCheckOneFile:
    """What an editor runs when you save a file."""

    @pytest.fixture(autouse=True)
    def untidy(self, site: Path) -> None:
        """Three files that need a change: one to sort, and two without an ID."""
        for name in ("c", "d"):
            text = f"- name: {name.upper()}\n  skills: [git]\n"
            (site / "projects" / f"{name}.yaml").write_text(text)

    def test_leaves_other_files_as_they_are(
        self, site: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        others = {p: p.read_text() for p in (site / "skills.yaml", site / "projects" / "d.yaml")}
        assert main(["check", "--fix", "projects/c.yaml"]) == 0
        assert capsys.readouterr().out == "changed projects/c.yaml\n1 file, 1 record, no problems\n"
        assert (site / "projects" / "c.yaml").read_text().startswith("- id: c\n")
        assert {p: p.read_text() for p in others} == others

    def test_a_new_id_differs_from_those_in_other_files(self, site: Path) -> None:
        (site / "projects" / "c.yaml").write_text("- name: A\n  skills: [git]\n")
        assert main(["check", "--fix", str(site / "projects" / "c.yaml")]) == 0
        assert (site / "projects" / "c.yaml").read_text().startswith("- id: a-2\n")

    def test_reports_only_that_file(self, site: Path, capsys: pytest.CaptureFixture[str]) -> None:
        (site / "projects" / "a.yaml").write_text("- id: a\n  name: A\n  skills: [rust]\n")
        (site / "projects" / "b.yaml").write_text("- [\n")
        assert main(["check", "projects/a.yaml"]) == 1
        problem, summary = capsys.readouterr().out.splitlines()
        assert problem == "projects/a.yaml: record 1 (line 1): skills.0: 'rust' is not in skills"
        assert summary == "1 problem found"

    @pytest.mark.usefixtures("site")
    def test_skips_a_file_without_records(self, capsys: pytest.CaptureFixture[str]) -> None:
        assert main(["check", "--fix", "models.py"]) == 0
        assert capsys.readouterr().out == "0 files, 0 records, no problems\n"

    @pytest.mark.usefixtures("site")
    def test_takes_files_on_both_sides_of_an_option(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert main(["check", "projects/a.yaml", "--format", "text", "projects/b.yaml"]) == 0
        assert capsys.readouterr().out == "2 files, 2 records, no problems\n"


class TestSort:
    def test_only_sorts(self, site: Path) -> None:
        assert main(["sort"]) == 0
        assert (site / "skills.yaml").read_text() == "- id: git\n- id: python\n"

    def test_leaves_a_missing_id_to_check_fix(self, site: Path) -> None:
        text = "- name: C\n  skills: [git]\n"
        (site / "projects" / "c.yaml").write_text(text)
        assert main(["sort"]) == 0
        assert (site / "projects" / "c.yaml").read_text() == text


class TestImport:
    def test_names_the_fields_that_it_leaves_out(
        self, site: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        (site / "new.csv").write_text("name,stars\nC,3\n")
        assert main(["import", "projects", "new.csv", "--file", "projects/a.yaml"]) == 0
        assert "left out, not in the model: stars" in capsys.readouterr().out

    def test_explains_a_wrong_map(self, site: Path, capsys: pytest.CaptureFixture[str]) -> None:
        (site / "new.csv").write_text("name\nC\n")
        assert main(["import", "projects", "new.csv", "--map", "name"]) == 1
        assert "'name' should look like theirs=ours" in capsys.readouterr().err


class TestDelete:
    def test_goes_on_after_a_yes(
        self, site: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        answer(monkeypatch, "y")
        assert main(["delete", "projects", "a"]) == 0
        assert (site / "projects" / "a.yaml").read_text() == "[]\n"
        output = capsys.readouterr().out
        assert "not used by any record after this: skills python" in output
        assert "`fiche prune` would remove them" in output

    def test_changes_nothing_when_the_input_ends(
        self, site: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        answer(monkeypatch)
        assert main(["delete", "projects", "a"]) == 1
        assert "id: a" in (site / "projects" / "a.yaml").read_text()
        assert "nothing was changed" in capsys.readouterr().out


class TestCommit:
    def test_needs_a_change(self, site: Path, capsys: pytest.CaptureFixture[str]) -> None:
        start_repository(site)
        assert main(["commit"]) == 1
        assert "no data files changed" in capsys.readouterr().err

    def test_repeats_what_git_says(self, site: Path, capsys: pytest.CaptureFixture[str]) -> None:
        start_repository(site)
        assert main(["describe", "--since", "nothing"]) == 1
        assert "git " in capsys.readouterr().err

    def test_works_in_one_repository(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        for name in ("one", "two"):
            (tmp_path / name).mkdir()
            (tmp_path / name / "a.csv").write_text("id\n1\n")
            start_repository(tmp_path / name)
        (tmp_path / "one" / "a.csv").write_text("id\n2\n")
        (tmp_path / "models.py").write_text(
            HEAD + "class M(BaseModel): id: str\n"
            "ONE = Collection(M, 'a.csv', root=HERE / 'one')\n"
            "TWO = Collection(M, 'a.csv', root=HERE / 'two')\n"
        )
        monkeypatch.chdir(tmp_path)
        assert main(["commit", "--store", "models.py"]) == 1
        assert "in different Git repositories" in capsys.readouterr().err

    def test_needs_an_earlier_version_that_can_be_read(
        self, site: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        good = (site / "skills.yaml").read_text()
        (site / "skills.yaml").write_text("- id: [\n")
        start_repository(site)
        (site / "skills.yaml").write_text(good)
        assert main(["describe"]) == 1
        assert "can't read the earlier version of skills" in capsys.readouterr().err

    def test_a_record_that_was_invalid_is_not_a_renamed_one(
        self, site: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        (site / "projects" / "b.yaml").write_text("- id: old\n")
        start_repository(site)
        (site / "projects" / "b.yaml").write_text("- id: b\n  name: B\n  skills: [git]\n")
        assert main(["describe"]) == 0
        assert "+ b\n- old" in capsys.readouterr().out

    def test_ids_alone_do_not_show_a_rename(
        self, site: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        start_repository(site)
        (site / "skills.yaml").write_text("- id: python\n- id: hg\n")
        (site / "projects" / "b.yaml").write_text("- id: b\n  name: B\n  skills: [hg]\n")
        assert main(["describe"]) == 0
        assert "+ hg\n- git" in capsys.readouterr().out

    def test_counts_records_that_are_the_same(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        (tmp_path / "models.py").write_text(
            HEAD + "class M(BaseModel): name: str\nVISITS = Collection(M, 'a.csv', root=HERE)\n"
        )
        (tmp_path / "a.csv").write_text("name\nAnn\n")
        start_repository(tmp_path)
        (tmp_path / "a.csv").write_text("name\nAnn\nAnn\n")
        monkeypatch.chdir(tmp_path)
        assert main(["describe", "--store", "models.py"]) == 0
        assert capsys.readouterr().out.count("+ ") == 1


class TestEditorFiles:
    def test_every_format_and_shape(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        (tmp_path / "models.py").write_text(
            HEAD + "class Tree(BaseModel):\n    name: str\n    parts: list['Tree'] = []\n"
            "TREES = Collection(Tree, 'trees.json', root=HERE)\n"
            "LISTED = Collection(Tree, 'listed.yaml', root=HERE, at='trees')\n"
            "MIXED = Collection(Tree, 'mixed/*', root=HERE)\n"
        )
        monkeypatch.chdir(tmp_path)
        assert main(["vscode", "--store", "models.py"]) == 0
        settings = (tmp_path / ".vscode" / "settings.json").read_text()
        assert '"/trees.json"' in settings
        assert '"mixed/*.yaml"' in settings
        listed = (tmp_path / ".vscode" / "schemas" / "listed.json").read_text()
        assert '"required": [\n    "trees"\n  ]' in listed

    def test_need_the_data_in_this_folder(
        self, site: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        (site / "elsewhere").mkdir()
        monkeypatch.chdir(site / "elsewhere")
        assert main(["vscode", "--store", "../models.py"]) == 1
        assert "is outside" in capsys.readouterr().err


class TestEditorCheck:
    """`fiche vscode --check` is for a hook, since a changed model makes the schemas old."""

    @pytest.mark.usefixtures("site")
    def test_passes_after_writing(self, capsys: pytest.CaptureFixture[str]) -> None:
        assert main(["vscode"]) == 0
        capsys.readouterr()
        assert main(["vscode", "--check"]) == 0
        assert capsys.readouterr().out == "up to date\n"

    def test_lists_what_is_missing_and_writes_nothing(
        self, site: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert main(["vscode", "--check"]) == 1
        *files, hint = capsys.readouterr().out.splitlines()
        assert ".vscode/settings.json: out of date" in files
        assert hint == "run `fiche vscode` to update"
        assert not (site / ".vscode").exists()

    def test_finds_a_schema_that_differs_from_its_model(
        self, site: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert main(["vscode"]) == 0
        schema = min((site / ".vscode/schemas").iterdir())
        schema.write_text(schema.read_text().replace('"properties"', '"old"'))
        capsys.readouterr()
        assert main(["vscode", "--check"]) == 1
        assert capsys.readouterr().out.splitlines()[0] == (
            f".vscode/schemas/{schema.name}: out of date"
        )

    def test_ignores_how_json_is_laid_out(self, site: Path) -> None:
        assert main(["vscode"]) == 0
        for path in (site / ".vscode").rglob("*.json"):
            path.write_text(json.dumps(json.loads(path.read_text()), indent=4))
        assert main(["vscode", "--check"]) == 0


def test_the_skill_names_the_rules_of_a_collection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "models.py").write_text(
        HEAD + "class M(BaseModel): name: str\n"
        "ITEMS = Collection(M, 'a.toml', root=HERE, at='items', unique=True)\n"
    )
    monkeypatch.chdir(tmp_path)
    assert main(["skill", "--store", "models.py"]) == 0
    text = (tmp_path / ".claude/skills/edit-data-files/SKILL.md").read_text()
    assert "no repeated records" in text
    assert "records are under `items`" in text
