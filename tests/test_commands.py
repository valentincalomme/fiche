import json
import subprocess
from pathlib import Path

import pytest
from pydantic import BaseModel, Field

from fiche import Collection, Store
from fiche.__main__ import main
from fiche._changes import describe, find_changes

MODELS = """
from pathlib import Path
from pydantic import BaseModel
from fiche import Collection

class Project(BaseModel, extra="forbid"):
    id: str
    name: str
    tags: set[str] = set()

PROJECTS = Collection(Project, "data/**/*.yaml", root=Path(__file__).parent, key="id")
"""


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True
    ).stdout


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "a.yaml").write_text("- {id: one, name: One}\n- {id: two, name: Two}\n")
    (tmp_path / "models.py").write_text(MODELS)
    (tmp_path / "pyproject.toml").write_text('[tool.fiche]\nstore = "models.py"\n')
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "user.name", "Test")
    git(tmp_path, "config", "user.email", "test@example.com")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-qm", "start")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_check(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["check"]) == 0
    assert capsys.readouterr().out == "1 collection, 2 records, no problems\n"
    (repo / "data" / "a.yaml").write_text("- {id: one}\n")
    assert main(["check"]) == 1
    problem, summary = capsys.readouterr().out.splitlines()
    assert problem.endswith("name: Field required")
    assert summary == "1 problem found"


def test_github_gets_no_summary(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["check", "--format", "github"]) == 0
    assert capsys.readouterr().out == ""


def test_export(repo: Path) -> None:
    assert main(["export", "site/data", "--format", "jsonl"]) == 0
    assert len((repo / "site/data/projects.jsonl").read_text().splitlines()) == 2


def test_invalid_data_exports_nothing(repo: Path) -> None:
    (repo / "data" / "a.yaml").write_text("- {id: one}\n")
    assert main(["export", "site"]) == 1
    assert not (repo / "site").exists()


def test_commit_describes_and_only_includes_data(repo: Path) -> None:
    (repo / "data" / "a.yaml").write_text("- {id: one, name: Uno}\n")
    (repo / "data" / "new.yaml").write_text("- {id: three, name: Three}\n")
    (repo / "other.txt").write_text("mine")
    git(repo, "add", "other.txt")
    assert main(["commit", "-m", "Yearly review."]) == 0
    assert git(repo, "log", "-1", "--format=%B").strip() == (
        "Update projects: 1 added, 1 removed, 1 changed\n\n"
        "Yearly review.\n\n"
        "projects:\n+ three\n- two\n~ one\n    name: One -> Uno"
    )
    assert git(repo, "status", "--short", "-uno") == "A  other.txt\n"


def test_commit_deleted_file(repo: Path) -> None:
    (repo / "data" / "b.yaml").write_text("- {id: three, name: Three}\n")
    assert main(["commit"]) == 0
    git(repo, "rm", "-q", "data/b.yaml")
    assert main(["commit"]) == 0
    assert git(repo, "log", "-1", "--format=%s") == "Remove three from projects\n"


def test_moving_records_is_not_a_change(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (repo / "data" / "a.yaml").rename(repo / "data" / "b.yaml")
    assert main(["describe"]) == 0
    assert capsys.readouterr().out == "Tidy projects files, same records\n"


def test_new_required_field(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (repo / "models.py").write_text(MODELS.replace("name: str", "name: str\n    year: int"))
    (repo / "data" / "a.yaml").write_text(
        "- {id: one, name: One, year: 1}\n- {id: two, name: Two, year: 2}\n"
    )
    assert main(["describe"]) == 0
    assert "~ one\n    year: (none) -> 1\n~ two\n    year: (none) -> 2" in capsys.readouterr().out


def test_invalid_data_is_not_committed(repo: Path) -> None:
    (repo / "data" / "a.yaml").write_text("- {id: one}\n")
    assert main(["commit"]) == 1
    assert git(repo, "log", "--format=%s") == "start\n"


def test_vscode_keeps_other_settings(repo: Path) -> None:
    settings = repo / ".vscode" / "settings.json"
    settings.parent.mkdir()
    settings.write_text('{"editor.tabSize": 2, "yaml.schemas": {"mine.json": "x.yaml"}}')
    assert main(["vscode"]) == 0
    assert main(["vscode"]) == 0
    assert json.loads(settings.read_text()) == {
        "editor.tabSize": 2,
        "yaml.schemas": {
            "mine.json": "x.yaml",
            ".vscode/schemas/projects.json": ["data/**/*.yaml"],
        },
    }


def test_vscode_leaves_commented_settings_alone(repo: Path) -> None:
    settings = repo / ".vscode" / "settings.json"
    settings.parent.mkdir()
    settings.write_text('{\n  // mine\n  "editor.tabSize": 2\n}')
    before = settings.read_text()
    assert main(["vscode"]) == 1
    assert settings.read_text() == before


def test_commit_recognises_records_by_unique_fields(repo: Path) -> None:
    links = MODELS.replace(', key="id"', ', unique="name"')
    (repo / "models.py").write_text(links)
    (repo / "data" / "a.yaml").write_text(
        "- {id: one, name: One}\n- {id: two, name: Two, tags: [x]}\n"
    )
    assert main(["commit"]) == 0
    assert git(repo, "log", "-1", "--format=%s") == "Update Two in projects (tags)\n"


def test_broken_reference_is_not_committed(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (repo / "models.py").write_text(
        MODELS.replace("tags: set[str]", 'tags: Annotated[set[str], Ref("projects")]').replace(
            "import Collection", "import Collection, Ref\nfrom typing import Annotated"
        )
    )
    (repo / "data" / "a.yaml").write_text("- {id: one, name: One, tags: [gone]}\n")
    assert main(["commit"]) == 1
    assert "tags.0: 'gone' is not in projects" in capsys.readouterr().err


def test_export_with_source(repo: Path) -> None:
    assert main(["export", "out", "--with-source"]) == 0
    records = json.loads((repo / "out" / "projects.json").read_text())
    assert records[1]["_source"] == {"file": "data/a.yaml", "position": "record 2"}


def test_store_option_and_missing_config(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (repo / "pyproject.toml").unlink()
    assert main(["check", "--store", "models.py"]) == 0
    with pytest.raises(SystemExit):
        main(["check"])
    assert "[tool.fiche]" in capsys.readouterr().err


def test_collection_left_out_of_the_store(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (repo / "models.py").write_text(
        MODELS.replace("import Collection", "import Collection, Store")
        + 'store = Store(other=Collection(Project, "data/*.yaml"))\n'
    )
    with pytest.raises(SystemExit):
        main(["check"])
    assert "PROJECTS is not in the Store" in capsys.readouterr().err


def test_check_fix(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (repo / "models.py").write_text(MODELS.replace('key="id"', 'key="id", sort="name"'))
    (repo / "data" / "a.yaml").write_text("- {id: two, name: Two}\n- {id: one, name: One}\n")
    assert main(["check"]) == 1
    assert "not sorted by name (fixable)" in capsys.readouterr().out
    assert main(["check", "--fix", "--dry-run"]) == 1
    assert "+- {id: one, name: One}" in capsys.readouterr().out
    assert (repo / "data" / "a.yaml").read_text().startswith("- {id: two")
    assert main(["check", "--fix"]) == 0
    assert (repo / "data" / "a.yaml").read_text().startswith("- {id: one")
    assert main(["describe"]) == 0
    assert capsys.readouterr().out.endswith("No data changes\n")


def test_populate_command(repo: Path) -> None:
    assert main(["populate", "projects"]) == 0
    assert (repo / "data" / "a.yaml").read_text() == (
        "- {id: one, name: One, tags: []}\n- {id: two, name: Two, tags: []}\n"
    )
    with pytest.raises(SystemExit):
        main(["sort", "nope"])


def test_github_format(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (repo / "models.py").write_text(MODELS.replace("**/*.yaml", "*.*"))
    (repo / "data" / "b,c.csv").write_text("id,name\n1,\n")
    (repo / "data" / "a.yaml").write_text("# Mine\n- {id: one}\n")
    (repo / "data" / "c.json").write_text('{"id": "three"}')
    assert main(["check", "--format", "github"]) == 1
    assert capsys.readouterr().out.splitlines() == [
        "::error file=data/a.yaml,line=2::record 1 (line 2): name: Field required",
        "::error file=data/b%2Cc.csv,line=2::line 2: name: Field required",
        "::error file=data/c.json::record 1: name: Field required",
    ]


def test_skill(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["skill"]) == 0
    assert main(["skill"]) == 0
    text = (repo / ".agents/skills/edit-data-files/SKILL.md").read_text()
    assert text == (repo / ".claude/skills/edit-data-files/SKILL.md").read_text()
    assert "| projects | `data/**/*.yaml` | `Project` in `models.py` | `id` is the ID |" in text

    class Skill(BaseModel, extra="forbid"):  # the format's own rules
        name: str = Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=64)
        description: str = Field(min_length=1, max_length=1024)

    skills = Collection(Skill, ".agents/skills/*/SKILL.md", root=repo).load()
    assert skills.source(skills[0]).path.parent.name == skills[0].name

    (repo / ".claude/skills/edit-data-files/SKILL.md").write_text("mine")
    assert main(["skill"]) == 1
    assert (repo / ".claude/skills/edit-data-files/SKILL.md").read_text() == "mine"


def test_commit_after_convert(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (repo / "notes.json").write_text('[{"unrelated": 1}]')
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "notes")
    (repo / "notes.json").unlink()
    assert main(["convert", "projects", "--to", "jsonl"]) == 0
    assert 'set the pattern of projects to "data/**/*.jsonl"' in capsys.readouterr().out
    (repo / "models.py").write_text(MODELS.replace("*.yaml", "*.jsonl"))
    assert main(["commit"]) == 0
    assert "same records" in capsys.readouterr().out
    # The removed file belongs to the commit, and the unrelated one doesn't.
    assert git(repo, "show", "--name-only", "--no-renames", "--format=").split() == [
        "data/a.jsonl",
        "data/a.yaml",
    ]


def test_describe_a_rename(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["rename", "projects", "one", "uno", "--yes"]) == 0
    capsys.readouterr()
    assert main(["describe"]) == 0
    assert capsys.readouterr().out == (
        "Rename one to uno in projects\n\nprojects:\none -> uno\n\n"
    ).replace("\n\n\n", "\n").removesuffix("\n")


def test_describe_an_edited_markdown_file(tmp_path: Path) -> None:
    class Note(BaseModel):
        title: str
        project: str

    note = tmp_path / "note.md"
    note.write_text("---\ntitle: T\nproject: a\n---\nText\n")
    git(tmp_path, "init", "-q")
    git(tmp_path, "add", "-A")
    git(tmp_path, "-c", "user.name=T", "-c", "user.email=t@example.com", "commit", "-qm", "x")
    note.write_text("---\ntitle: T\nproject: b\n---\nText\n")
    store = Store(notes=Collection(Note, "*.md", root=tmp_path))
    assert describe(find_changes(store)) == (
        "Update T in notes (project)\n\nnotes:\n~ T\n    project: a -> b"
    )


def test_values_on_both_sides_of_an_option(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["add", "projects", "id=three", "--no-input", "name=Three"]) == 0
    assert main(["delete", "projects", "one", "--dry-run", "three"]) == 0
    out = capsys.readouterr().out
    assert "delete projects one" in out
    assert "delete projects three" in out
    with pytest.raises(SystemExit):
        main(["add", "projects", "id=four", "--nope", "name=Four"])
    with pytest.raises(SystemExit):
        main(["check", "projects"])


def test_vscode_updates_its_own_entries_in_tombi_toml(repo: Path) -> None:
    def files(pattern: str) -> None:
        (repo / "models.py").write_text(MODELS.replace("data/**/*.yaml", pattern))

    tombi = repo / "tombi.toml"
    mine = '# mine\ntoml-version = "v1.0.0"\n\n[[schemas]]\npath = "a.json"  # mine too\n'
    entry = '[[schemas]]\npath = ".vscode/schemas/projects.json"\ninclude = ["{}"]\n'
    tombi.write_text(mine)
    files("data/*.toml")
    assert main(["vscode"]) == 0
    assert tombi.read_text() == mine + "\n" + entry.format("data/*.toml")
    tombi.write_text(tombi.read_text() + "\n[lint]\n")
    files("data/**/*.toml")
    assert main(["vscode"]) == 0
    assert main(["vscode"]) == 0
    assert tombi.read_text() == mine + "\n" + entry.format("data/**/*.toml") + "\n[lint]\n"
    files("data/*.yaml")
    assert main(["vscode"]) == 0
    assert tombi.read_text() == mine + "\n[lint]\n"


def test_vscode_leaves_an_edited_entry_in_tombi_toml_alone(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (repo / "models.py").write_text(MODELS.replace("*.yaml", "*.toml"))
    tombi = repo / "tombi.toml"
    tombi.write_text('[[schemas]]\ninclude = ["x.toml"]\npath = ".vscode/schemas/projects.json"\n')
    before = tombi.read_text()
    assert main(["vscode"]) == 1
    assert "was edited, remove it first" in capsys.readouterr().err
    assert tombi.read_text() == before


def test_commit_after_removing_a_repeated_field(repo: Path) -> None:
    (repo / "data" / "a.yaml").write_text("- {id: one, name: Uno, name: One}\n")
    git(repo, "commit", "-qam", "twice")
    assert main(["commit"]) == 1
    (repo / "data" / "a.yaml").write_text("- {id: one, name: Uno}\n")
    assert main(["commit"]) == 0
    assert git(repo, "log", "-1", "--format=%s") == "Update one in projects (name)\n"


@pytest.mark.parametrize(
    ("code", "message"),
    [
        ("import json\nimport nothing_here\n", "models.py, line 2: No module named 'nothing_here'"),
        ("x = 1\ndef (\n", "models.py, line 2: invalid syntax"),
        ("{}['a']\n", "models.py, line 1: KeyError: 'a'"),
        ("import helper_with_error\n", "helper_with_error.py, line 2: name 'x' is not defined"),
        ("import json\njson.loads('')\n", "models.py, line 2: Expecting value"),
    ],
)
def test_a_store_file_that_fails(
    repo: Path, capsys: pytest.CaptureFixture[str], code: str, message: str
) -> None:
    (repo / "helper_with_error.py").write_text("\nx\n")
    (repo / "models.py").write_text(code)
    with pytest.raises(SystemExit) as stopped:
        main(["check"])
    assert stopped.value.code == 2
    assert f"error: {message}" in capsys.readouterr().err
