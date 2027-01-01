"""Commands that set up other tools for the data."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from fiche._commands.arguments import Flag
from fiche._commands.base import Action, Call, Command
from fiche._editor import plan_editor_files, write_editor_files
from fiche._paths import near
from fiche._skill import plan_skill, write_skill

if TYPE_CHECKING:
    from collections.abc import Mapping


class SetUpVscode(Action):
    def run(self, call: Call) -> int:
        collections = {
            f"{which}.{name}" if len(call.stores) > 1 else name: collection
            for which, each in call.stores.items()
            for name, collection in each.collections.items()
        }
        files, report = plan_editor_files(collections, Path.cwd())
        if call.args.check:
            return _out_of_date(files, "vscode")
        write_editor_files(files)
        print("\n".join(report))
        return 0


class WriteSkill(Action):
    def run(self, call: Call) -> int:
        skills = plan_skill(call.stores, call.store_path, call.args.store)
        if call.args.check:
            return _out_of_date(skills, "skill")
        write_skill(skills)
        print("\n".join(near(path) for path in skills) or "up to date")
        return 0


def _out_of_date(files: Mapping[Path, str], command: str) -> int:
    for path in sorted(files):
        print(f"{near(path)}: out of date")
    print(f"run `fiche {command}` to update" if files else "up to date")
    return 1 if files else 0


ONLY_CHECK = Flag("--check", "only list the files that are out of date")

VSCODE = Command(
    "vscode",
    "set up autocomplete and linting in this folder",
    SetUpVscode(),
    ONLY_CHECK,
    every_store=True,
)
SKILL = Command(
    "skill",
    "write instructions for AI agents that edit the data files",
    WriteSkill(),
    ONLY_CHECK,
    every_store=True,
)
