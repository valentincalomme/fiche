"""Tests for facts that are written in more than one file.

Nobody should have to remember the other places. If a fact changes in one file, the test
fails and names the file that still has to follow.
"""

import re
import tomllib
from pathlib import Path

import pytest

from fiche import __version__

ROOT = Path(__file__).parent.parent
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
# The classifiers say which versions of Python are supported.
SUPPORTED = re.findall(r"Python :: (3\.\d+)", "\n".join(PROJECT["classifiers"]))


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def table(path: str, heading: str) -> list[str]:
    """The names in the first column of the table with this heading."""
    _, _, rest = read(path).partition(f"| {heading} |")
    rows, _, _ = rest.partition("\n\n")
    return re.findall(r"^\| `([^`]+)`", rows, flags=re.MULTILINE)


class TestPythonVersions:
    def test_installers_accept_them(self) -> None:
        assert PROJECT["requires-python"] == f">={SUPPORTED[0]}"

    def test_the_justfile_has_them(self) -> None:
        text = read("justfile")
        minor = int(SUPPORTED[-1].removeprefix("3."))
        assert dict(re.findall(r'^(\w+) := "(3\.\d+)"', text, flags=re.MULTILINE)) == {
            "oldest": SUPPORTED[0],
            "newest": SUPPORTED[-1],
            "upcoming": f"3.{minor + 1}",
        }
        assert re.findall(r'\(test-on "([^"]+)"\)', text) == SUPPORTED

    @pytest.mark.parametrize("workflow", ["ci", "full-tests"])
    def test_the_workflows_test_them(self, workflow: str) -> None:
        text = read(f".github/workflows/{workflow}.yml")
        assert re.findall(r'^ +- "(3\.\d+)"$', text, flags=re.MULTILINE) == SUPPORTED

    def test_other_systems_test_the_oldest_and_newest(self) -> None:
        found = re.findall(r'\{ os: (\w+), python: "([^"]+)" \}', read(".github/workflows/ci.yml"))
        ends = (SUPPORTED[0], SUPPORTED[-1])
        assert found == [(system, v) for system in ("macos", "windows") for v in ends]

    @pytest.mark.parametrize("page", ["README.md", "docs/start/index.md"])
    def test_the_documentation_names_the_oldest(self, page: str) -> None:
        assert f"You need Python {SUPPORTED[0]} or later." in read(page)


def test_the_package_has_one_version() -> None:
    assert PROJECT["version"] == __version__, "change the version with `just release` only"


def test_the_examples_for_ci_use_this_version() -> None:
    found = re.findall(r"v(\d+\.\d+\.\d+\w*)", read("docs/guides/ci.md"))
    assert set(found) == {__version__}


@pytest.mark.parametrize("name", ["README.md", "CHANGELOG.md"])
def test_links_also_work_outside_the_repository(name: str) -> None:
    relative = re.findall(r"\]\((?!https://)[^)]*\)", read(name))
    assert relative == [], f"PyPI and GitHub releases show {name}, so use full links"


@pytest.mark.parametrize("name", ["data.py", "step1/links.yaml", "pyproject.toml"])
def test_the_readme_shows_the_files_of_the_quick_start(name: str) -> None:
    example = read(f"tests/usage/quickstart/{name}")
    assert f"\n{example}```" in read("README.md"), f"copy tests/usage/quickstart/{name} to it"


def test_the_readme_shows_the_output_of_the_quick_start() -> None:
    [shown] = re.findall(r"```console\n(.*?)```", read("README.md"), flags=re.DOTALL)
    assert shown in read("docs/start/index.md")


def test_the_badge_for_coverage_finds_the_limit() -> None:
    assert "main%2F.config%2Fcoverage.toml&query=%24.report.fail_under" in read("README.md")
    assert tomllib.loads(read(".config/coverage.toml"))["report"]["fail_under"] == 100


def test_the_inputs_of_the_action_are_explained() -> None:
    inputs, _, _ = read("action.yml").partition("\nruns:")
    names = re.findall(r"^  ([\w-]+):$", inputs, flags=re.MULTILINE)
    assert table("docs/guides/ci.md", "Input") == names


def test_hooks_have_no_versions_of_their_own() -> None:
    hooks = read(".pre-commit-config.yaml")
    sources = set(re.findall(r"^ *- repo: (\S+)", hooks, flags=re.MULTILINE))
    # The hook of slimify is there to try it out, and the test below compares its version.
    sources.discard("https://github.com/valentincalomme/slimify")
    assert sources == {"builtin", "local"}, "add the tool to pyproject.toml and `just lint`"


def test_slimify_has_one_version() -> None:
    packages = tomllib.loads(read("uv.lock"))["package"]
    [locked] = [package["version"] for package in packages if package["name"] == "slimify"]
    for name in (".pre-commit-config.yaml", ".github/workflows/ci.yml"):
        found = re.findall(r"slimify(?:@|\n +rev: )\w{40} # v(\S+)", read(name))
        assert found == [locked], f"change the version of slimify in {name}"


def test_the_types_of_commits_are_explained() -> None:
    [types] = re.findall(r"\((feat\|[a-z|]+)\)", read(".config/commitizen.toml"))
    assert table("docs/contributing/pull-requests.md", "Type") == types.split("|")


def test_the_commands_for_contributors_exist() -> None:
    recipes = set(re.findall(r"^([a-z][\w-]*)(?: .*?)?:(?!=)", read("justfile"), re.MULTILINE))
    pages = [ROOT / "changes/README.md", ROOT / "CONTRIBUTING.md", *(ROOT / "docs").rglob("*.md")]
    text = "\n".join(page.read_text(encoding="utf-8") for page in pages)
    used = set(re.findall(r"(?:`|^)just ([a-z][\w-]*)", text, flags=re.MULTILINE))
    assert used
    assert used <= recipes


def test_the_required_check_waits_for_every_job() -> None:
    _, _, text = read(".github/workflows/ci.yml").partition("\njobs:\n")
    jobs = re.findall(r"^  ([\w-]+):$", text, flags=re.MULTILINE)
    [needs] = re.findall(r"^    needs: \[(.+)\]$", text, flags=re.MULTILINE)
    assert [*needs.split(", "), "passed"] == jobs
