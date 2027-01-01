"""Commands that change records."""

from __future__ import annotations

import sys
import webbrowser
from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

from fiche._collection import file_name
from fiche._commands.arguments import COLLECTION, DRY_RUN, FILE, YES, Flag, Option, Word, Words
from fiche._commands.base import Action, Call, Command, UsageError
from fiche._commands.output import apply, confirm, count
from fiche._fix import write
from fiche._links import plan_delete, plan_prune, plan_rename, plan_set
from fiche._paths import near
from fiche._server import EditServer
from fiche._wizard import add, read_fields, show

if TYPE_CHECKING:
    from fiche._links import Deletion


class AddRecord(Action):
    def run(self, call: Call) -> int:
        store, args = call.store, call.args
        ask = sys.stdin.isatty() and not args.no_input
        try:
            given = read_fields(store, args.name, args.values)
            addition = add(store, args.name, given, args.file, ask=ask)
            ((path, record),) = addition.added
            if ask and not args.dry_run:
                print(f"\n{show(record)}")
                answer = input(f"Add this to {near(path)}? (Y/n) ")
                if answer.strip().lower() not in ("", "y", "yes"):
                    print("nothing was added")
                    return 1
        except (EOFError, KeyboardInterrupt):
            print("\nnothing was added", file=sys.stderr)
            return 1
        collection = store.collections[args.name]
        if args.dry_run or collection.key is None:
            apply(addition.changes, args.dry_run)
            return 0
        write(addition.changes)
        print(f"added {record[file_name(collection.model, collection.key)]} to {near(path)}")
        return 0


class SetFields(Action):
    def run(self, call: Call) -> int:
        store, args = call.store, call.args
        removed = [
            name
            for name, equals, value in (v.partition("=") for v in args.values)
            if equals and not value
        ]
        given = [v for v in args.values if v.removesuffix("=") not in removed]
        values = read_fields(store, args.name, given)
        setting = plan_set(store, args.name, args.key, values, removed)
        if not setting.changes:
            print("nothing to change")
        apply(setting.changes, args.dry_run)
        for problem in setting.unused:
            print(f"after this, {problem}")
        return 0


class ServePage(Action):
    def run(self, call: Call) -> int:
        store, args = call.store, call.args
        try:
            server = EditServer(store, args.port)
        except (OSError, OverflowError) as error:
            raise UsageError(f"can't use port {args.port}: {error}") from error
        # Flushed, because a program that starts this one waits for the address
        print(f"{server.url}\nPress Ctrl+C to stop", flush=True)
        if not args.no_browser:
            webbrowser.open(server.url)
        with server:
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                print()
        return 0


class RenameKey(Action):
    def run(self, call: Call) -> int:
        store, args = call.store, call.args
        renaming = plan_rename(store, args.name, args.old, args.new)
        for effect in renaming.linked:
            print(f"{effect.name} {effect.label}: {effect.reason}")
        if not renaming.linked:
            print(f"no other record refers to {args.old}")
        return confirm(f"Rename {args.old} to {args.new}?", renaming.changes, args)


class Selection(ABC):
    """Chooses what has to go."""

    @abstractmethod
    def plan(self, call: Call) -> Deletion:
        """What to delete, and what that does to other records."""


class ByKey(Selection):
    def plan(self, call: Call) -> Deletion:
        return plan_delete(call.store, call.args.name, call.args.keys)


class Leftovers(Selection):
    """What was left after someone removed records by hand."""

    def plan(self, call: Call) -> Deletion:
        return plan_prune(call.store)


class DeleteRecords(Action):
    def __init__(self, selection: Selection) -> None:
        self.selection = selection

    def run(self, call: Call) -> int:
        deletion = self.selection.plan(call)
        for title, effects in (
            ("delete", deletion.deleted),
            ("change", deletion.cleared),
            ("left alone, because on_delete is restrict:", deletion.left),
        ):
            for effect in effects:
                reason = f": {effect.reason}" if effect.reason else ""
                print(f"{title} {effect.name} {effect.label} ({near(effect.path)}){reason}")
        if not deletion.changes:
            print("nothing to clean up")
            return 1 if deletion.left else 0
        question = f"Delete {count(len(deletion.deleted))}"
        if deletion.cleared:
            question += f" and change {len(deletion.cleared)}"
        result = confirm(f"{question}?", deletion.changes, call.args)
        if deletion.unused:
            print(f"not used by any record after this: {', '.join(deletion.unused)}")
            print("`fiche prune` would remove them")
        return 1 if deletion.left else result


ADD = Command(
    "add",
    "add a record, asking for its fields",
    AddRecord(),
    COLLECTION,
    Words("values", shown_as="field=value"),
    Flag("--no-input", "never ask, fail if a field is missing"),
    FILE,
    DRY_RUN,
)
SET = Command(
    "set",
    "change fields of a record",
    SetFields(),
    COLLECTION,
    Word("key"),
    Words("values", "without a value, the field is removed", shown_as="field=value", required=True),
    DRY_RUN,
)
EDIT = Command(
    "edit",
    "add, change and delete records in a web page on this computer",
    ServePage(),
    Option("--port", kind=int, default=0, about="where the page is (default: any free port)"),
    Flag("--no-browser", "only print the address of the page"),
)
RENAME = Command(
    "rename",
    "change a record's key, and every link to it",
    RenameKey(),
    COLLECTION,
    Word("old"),
    Word("new"),
    YES,
    DRY_RUN,
)
DELETE = Command(
    "delete",
    "remove records, and what depends on them",
    DeleteRecords(ByKey()),
    COLLECTION,
    Words("keys", shown_as="key", required=True),
    YES,
    DRY_RUN,
)
PRUNE = Command(
    "prune",
    "clean up after records that were removed by hand",
    DeleteRecords(Leftovers()),
    YES,
    DRY_RUN,
)
