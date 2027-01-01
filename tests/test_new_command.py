"""What it takes to add a command: an object, and a place in COMMANDS."""

import sys
from pathlib import Path

import pytest

from fiche import __main__ as cli
from fiche._commands.arguments import COLLECTION, Option
from fiche._commands.base import Action, Call, Command, UsageError
from fiche._errors import FicheError

DATA = """
from fiche import Record, Store

store = Store(".")

@store.collection("tools.yaml")
class Tool(Record):
    name: str
"""


class CountRecords(Action):
    def run(self, call: Call) -> int:
        if call.args.more_than < 0:
            raise UsageError("--more-than can't be negative")
        number = len(call.store.load()[call.args.name])
        if number <= call.args.more_than:
            raise FicheError(f"only {number}")
        sys.stdout.write(f"{number}\n")
        return 0


COUNT = Command(
    "count",
    "count the records of a collection",
    CountRecords(),
    COLLECTION,
    Option("--more-than", kind=int, default=0),
)


@pytest.fixture(autouse=True)
def tools(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "COMMANDS", (*cli.COMMANDS, COUNT))
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data.py").write_text(DATA)
    (tmp_path / "pyproject.toml").write_text('[tool.fiche]\nstore = "data.py"\n')
    (tmp_path / "tools.yaml").write_text("- {name: git}\n- {name: uv}\n")


def test_it_gets_the_store(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["count", "tools"]) == 0
    assert capsys.readouterr().out == "2\n"


def test_its_collection_is_checked(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit, match="2"):
        cli.main(["count", "tool"])
    assert "no collection called tool, only tools" in capsys.readouterr().err


def test_a_problem_is_shown_without_a_traceback(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["count", "tools", "--more-than", "5"]) == 1
    assert capsys.readouterr().err == "only 2\n"


def test_a_wrong_call_is_told_apart_from_a_problem(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit, match="2"):
        cli.main(["count", "tools", "--more-than", "-1"])
    assert "error: --more-than can't be negative" in capsys.readouterr().err


@pytest.mark.parametrize("command", cli.COMMANDS, ids=lambda command: command.name)
def test_every_command_can_explain_itself(
    command: Command, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit, match="0"):
        cli.main([command.name, "--help"])
    assert "--store" in capsys.readouterr().out
