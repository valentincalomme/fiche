"""Commands that use the history of the files in Git."""

from __future__ import annotations

import sys

from fiche._changes import commit, describe, find_changes
from fiche._commands.arguments import COLLECTION, Option, Word
from fiche._commands.base import Action, Call, Command
from fiche._history import log


class ShowLog(Action):
    def run(self, call: Call) -> int:
        store, args = call.store, call.args
        history = log(store.collections[args.name], args.name, args.key)
        print("\n".join(history.lines))
        for note in history.notes:
            print(note, file=sys.stderr)
        return 0


class DescribeChanges(Action):
    def run(self, call: Call) -> int:
        print(describe(find_changes(call.store, call.args.since), call.args.note))
        return 0


class CommitChanges(Action):
    def run(self, call: Call) -> int:
        print(commit(call.store, call.args.note))
        return 0


NOTE = Option("-m", "--note", about="why the data changed, added to the message")

LOG = Command(
    "log",
    "show when a record was added, changed and removed",
    ShowLog(),
    COLLECTION,
    Word("key"),
)
DESCRIBE = Command(
    "describe",
    "print a commit message for the data changes",
    DescribeChanges(),
    Option("--since", default="HEAD", about="Git revision (default: HEAD)"),
    NOTE,
)
COMMIT = Command("commit", "commit the data files with that message", CommitChanges(), NOTE)
