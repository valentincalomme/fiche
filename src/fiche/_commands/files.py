"""Commands that take records from other files, or write them to some."""

from __future__ import annotations

import sys
import warnings
from pathlib import Path
from typing import TYPE_CHECKING

from fiche._commands.arguments import COLLECTION, DRY_RUN, FILE, Flag, OneOf, Option, Repeated, Word
from fiche._commands.base import Action, Call, Command
from fiche._commands.output import apply, count
from fiche._move import MoveError, plan_convert, plan_import

if TYPE_CHECKING:
    from fiche._store import StoreData


class ImportRecords(Action):
    def run(self, call: Call) -> int:
        store, args = call.store, call.args
        names = {}
        for pair in args.map:
            theirs, equals, ours = pair.partition("=")
            if not equals:
                raise MoveError(f"--map {pair!r} should look like theirs=ours")
            names[theirs] = ours
        addition = plan_import(
            store,
            args.name,
            args.source,
            at=args.at,
            names=names,
            skip_duplicates=args.on_duplicate == "skip",
            file=args.file,
        )
        apply(addition.changes, args.dry_run)
        skipped = f", {addition.skipped} skipped as duplicates" if addition.skipped else ""
        print(f"{count(len(addition.added))} {'to add' if args.dry_run else 'added'}{skipped}")
        if addition.ignored:
            print(f"left out, not in the model: {', '.join(addition.ignored)}")
        return 0


class ConvertFiles(Action):
    def run(self, call: Call) -> int:
        store, args = call.store, call.args
        conversion = plan_convert(
            store, args.name, to=args.to, into=args.into, drop_comments=args.drop_comments
        )
        apply(conversion.changes, args.dry_run)
        print(f"{count(conversion.records)} {'to convert' if args.dry_run else 'converted'}")
        if conversion.new_pattern is not None:
            pattern = f'the pattern of {args.name} to "{conversion.new_pattern}"'
            print(f"now set {pattern} in {call.store_path.as_posix()}")
        return 0


class ExportFiles(Action):
    def run(self, call: Call) -> int:
        store, args = call.store, call.args
        # Loads everything first, so that invalid data writes nothing.
        data = store.load()
        for name, records in data.items():
            path = args.folder / f"{name}.{args.format}"
            records.export(path, with_source=args.with_source)
            print(f"{path.as_posix()}: {count(len(records))}")
        _mention_hidden(data)
        return 0


class WriteDatabase(Action):
    def run(self, call: Call) -> int:
        store, args = call.store, call.args
        data = store.load()
        with warnings.catch_warnings(record=True) as notes:
            warnings.simplefilter("always")
            data.to_sqlite(
                args.database, with_source=args.with_source, with_history=args.with_history
            )
        for note in notes:
            print(note.message, file=sys.stderr)
        tables = ", ".join(f"{n} ({len(r)})" for n, r in data.items())
        print(f"{args.database.as_posix()}: {tables}")
        _mention_hidden(data)
        return 0


def _mention_hidden(data: StoreData) -> None:
    """Say which fields hold asterisks now, or a site could show those as if they were the value."""
    for name, records in data.items():
        if hidden := records._hidden():
            print(f"{name}: {', '.join(hidden)} {'is' if len(hidden) == 1 else 'are'} hidden")


WITH_SOURCE = Flag("--with-source", "add each record's file and position")

IMPORT = Command(
    "import",
    "add the records of another file",
    ImportRecords(),
    COLLECTION,
    Word("source", "file to read, in any supported format", kind=Path),
    Option("--at", about="the top-level entry that holds the records"),
    Repeated("--map", "rename a field, or leave it out with THEIRS=", shown_as="THEIRS=OURS"),
    Option(
        "--on-duplicate",
        choices=["error", "skip"],
        default="error",
        about="what to do with a record that you already have (default: error)",
    ),
    FILE,
    DRY_RUN,
)
CONVERT = Command(
    "convert",
    "change the format or layout of a collection's files",
    ConvertFiles(),
    COLLECTION,
    OneOf(
        Option("--to", shown_as="FORMAT", about="such as yaml, keeping file names"),
        Option(
            "--into",
            shown_as="PATH",
            about="one file for all records, or one for each such as 'projects/{id}.yaml'",
        ),
    ),
    Flag("--drop-comments", "convert files that have comments"),
    DRY_RUN,
)
EXPORT = Command(
    "export",
    "write each collection to a folder, for a site build to use",
    ExportFiles(),
    Word("folder", "where to write NAME.json", kind=Path),
    Option("--format", choices=["json", "jsonl"], default="json"),
    WITH_SOURCE,
    only_reads=True,
)
SQLITE = Command(
    "sqlite",
    "write every collection to a SQLite database",
    WriteDatabase(),
    Word("database", "file to write, rebuilt each time", kind=Path),
    Flag("--with-history", "add tables with every version of each record, from Git"),
    WITH_SOURCE,
    only_reads=True,
)
