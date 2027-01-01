"""The `fiche` command."""

from __future__ import annotations

import argparse
import importlib.util
import sys
import tomllib
import traceback
import warnings
import webbrowser
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

from fiche import __version__
from fiche._changes import ChangesError, commit, describe, find_changes
from fiche._collection import Collection, CollectionError, Problem, file_name
from fiche._editor import EditorError, plan_editor_files, write_editor_files
from fiche._fix import Change, FixError, plan, write
from fiche._history import log
from fiche._links import plan_delete, plan_prune, plan_rename, plan_set
from fiche._move import MoveError, plan_convert, plan_import
from fiche._paths import from_here, near
from fiche._record import Record
from fiche._server import EditServer
from fiche._skill import GUIDE, SkillError, plan_skill, write_skill
from fiche._sqlite import SqliteError
from fiche._store import Store
from fiche._wizard import add, read_fields, show

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

    from fiche._store import StoreData


def make_parser() -> argparse.ArgumentParser:
    """Return the parser with every command and option."""
    parser = argparse.ArgumentParser(
        prog="fiche",
        # Agents run --help first. The other formatter would break a long path over two lines.
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=f"documentation: https://valentincalomme.github.io/fiche/\n"
        "instructions for AI agents in your project: fiche skill\n"
        f"guide for AI agents: {near(GUIDE)}",
    )
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, text in (
        ("check", "validate every file"),
        ("sort", "order the records in each file"),
        ("populate", "write default values out"),
        ("add", "add a record, asking for its fields"),
        ("import", "add the records of another file"),
        ("convert", "change the format or layout of a collection's files"),
        ("set", "change fields of a record"),
        ("edit", "add, change and delete records in a web page on this computer"),
        ("rename", "change a record's key, and every link to it"),
        ("delete", "remove records, and what depends on them"),
        ("prune", "clean up after records that were removed by hand"),
        ("export", "write each collection to a folder, for a site build to use"),
        ("sqlite", "write every collection to a SQLite database"),
        ("vscode", "set up autocomplete and linting in this folder"),
        ("skill", "write instructions for AI agents that edit the data files"),
        ("log", "show when a record was added, changed and removed"),
        ("describe", "print a commit message for the data changes"),
        ("commit", "commit the data files with that message"),
    ):
        command = commands.add_parser(name, help=text)
        command.add_argument(
            "--store",
            metavar="FILE[:NAME]",
            help="Python file that defines the collections, and which store to use if it has "
            "several, such as data.py:dev (default: store in [tool.fiche] of ./pyproject.toml)",
        )
        if name == "check":
            command.add_argument(
                "files",
                nargs="*",
                type=Path,
                metavar="file",
                help="only change and report these files (default: all)",
            )
            command.add_argument(
                "--fix",
                action="store_true",
                help="sort, add missing IDs and write defaults where the collection asks for it",
            )
            command.add_argument(
                "--format",
                choices=["text", "github"],
                default="text",
                help="github shows problems on the files in a pull request",
            )
        if name in ("sort", "populate"):
            command.add_argument("names", nargs="*", help="collections (default: all)")
        if name in ("add", "import", "convert", "set", "rename", "delete", "log"):
            command.add_argument("name", help="collection")
        if name == "add":
            command.add_argument("values", nargs="*", metavar="field=value")
            command.add_argument(
                "--no-input", action="store_true", help="never ask, fail if a field is missing"
            )
        if name == "set":
            command.add_argument("key")
            command.add_argument(
                "values",
                nargs="+",
                metavar="field=value",
                help="without a value, the field is removed",
            )
        if name == "edit":
            command.add_argument(
                "--port", type=int, default=0, help="where the page is (default: any free port)"
            )
            command.add_argument(
                "--no-browser", action="store_true", help="only print the address of the page"
            )
        if name == "rename":
            command.add_argument("old")
            command.add_argument("new")
        if name == "log":
            command.add_argument("key")
        if name == "delete":
            command.add_argument("keys", nargs="+", metavar="key")
        if name in ("rename", "delete", "prune"):
            command.add_argument("--yes", action="store_true", help="don't ask first")
        if name == "import":
            command.add_argument("source", type=Path, help="file to read, in any supported format")
            command.add_argument("--at", help="the top-level entry that holds the records")
            command.add_argument(
                "--map",
                action="append",
                default=[],
                metavar="THEIRS=OURS",
                help="rename a field, or leave it out with THEIRS=",
            )
            command.add_argument(
                "--on-duplicate",
                choices=["error", "skip"],
                default="error",
                help="what to do with a record that you already have (default: error)",
            )
        if name in ("add", "import"):
            command.add_argument("--file", help="where to add to (default: the only file)")
        if name == "convert":
            target = command.add_mutually_exclusive_group(required=True)
            target.add_argument("--to", metavar="FORMAT", help="such as yaml, keeping file names")
            target.add_argument(
                "--into",
                metavar="PATH",
                help="one file for all records, or one for each such as 'projects/{id}.yaml'",
            )
            command.add_argument(
                "--drop-comments", action="store_true", help="convert files that have comments"
            )
        if name in (
            "check",
            "sort",
            "populate",
            "add",
            "import",
            "convert",
            "set",
            "rename",
            "delete",
            "prune",
        ):
            command.add_argument(
                "--dry-run", action="store_true", help="show the changes without writing them"
            )
        if name == "export":
            command.add_argument("folder", type=Path, help="where to write NAME.json")
            command.add_argument("--format", choices=["json", "jsonl"], default="json")
        if name == "sqlite":
            command.add_argument("database", type=Path, help="file to write, rebuilt each time")
            command.add_argument(
                "--with-history",
                action="store_true",
                help="add tables with every version of each record, from Git",
            )
        if name in ("export", "sqlite"):
            command.add_argument(
                "--with-source", action="store_true", help="add each record's file and position"
            )
        if name in ("vscode", "skill"):
            command.add_argument(
                "--check", action="store_true", help="only list the files that are out of date"
            )
        if name == "describe":
            command.add_argument("--since", default="HEAD", help="Git revision (default: HEAD)")
        if name in ("describe", "commit"):
            command.add_argument("-m", "--note", help="why the data changed, added to the message")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run a command, and return 0 if all is well, 1 for problems or 2 for a wrong call."""
    parser = make_parser()
    args, rest = parser.parse_known_args(argv)
    # argparse doesn't accept positional arguments on both sides of an option, and before
    # Python 3.12 an option can also end them before the first one.
    more = {
        "check": "files",
        "add": "values",
        "set": "values",
        "sort": "names",
        "populate": "names",
        "delete": "keys",
    }
    if rest and (args.command not in more or any(r.startswith("-") for r in rest)):
        parser.error(f"unrecognized arguments: {' '.join(rest)}")
    if rest:
        getattr(args, more[args.command]).extend(map(Path, rest) if "files" in args else rest)

    try:
        store_path, chosen_store = _split(args.store or _configured_store())
        stores = _load_stores(store_path, chosen_store)
    except (OSError, TypeError, ValueError) as error:
        parser.error(str(error))
    # These are about all data, so that a hook can't miss any. The others change or
    # copy one store, and guessing between prod and dev could change the wrong one.
    if len(stores) > 1 and args.command not in ("check", "vscode", "skill"):
        parser.error(_which(store_path, stores))
    store = next(iter(stores.values()))
    if "name" in args and args.name not in store.collections:
        parser.error(f"no collection called {args.name}, only {', '.join(store.collections)}")
    try:
        if args.command == "add":
            return _add(store, args)
        if args.command == "import":
            _import(store, args)
        elif args.command == "convert":
            _convert(store, store_path, args)
        elif args.command == "set":
            _set(store, args)
        elif args.command == "edit":
            try:
                server = EditServer(store, args.port)
            except (OSError, OverflowError) as error:
                parser.error(f"can't use port {args.port}: {error}")
            _edit(server, browser=not args.no_browser)
        elif args.command == "rename":
            return _rename(store, args)
        elif args.command in ("delete", "prune"):
            return _delete(store, args)
        elif args.command in ("sort", "populate"):
            unknown = [n for n in args.names if n not in store.collections]
            if unknown:
                parser.error(f"no collection called {', '.join(unknown)}")
            chosen = {n: c for n, c in store.collections.items() if n in args.names}
            _apply(plan(chosen or store.collections, {args.command}), args.dry_run)
        elif args.command == "check":
            if args.dry_run and not args.fix:
                parser.error("--dry-run goes with --fix")
            missing = [p.as_posix() for p in args.files if not p.is_file()]
            if missing:
                parser.error(f"no file called {', '.join(missing)}")
            files = _with_records(stores.values(), args.files) if args.files else None
            if args.fix:
                for each in stores.values():
                    fixes = plan(each.collections, {"keys", "sort", "defaults"}, files)
                    _apply(fixes, args.dry_run)
            checked = [each._check(files) for each in stores.values()]
            problems = [p for found, _ in checked for p in found]
            for problem in problems:
                print(_github(problem) if args.format == "github" else _short(problem))
            if args.format == "text":
                if files is None:
                    what = _count(sum(len(s.collections) for s in stores.values()), "collection")
                else:
                    what = _count(len(files), "file")
                print(_summary(what, sum(n for _, n in checked), len(problems)))
            return 1 if problems else 0
        elif args.command == "export":
            # Loads everything first, so that invalid data writes nothing.
            data = store.load()
            for name, records in data.items():
                path = args.folder / f"{name}.{args.format}"
                records.export(path, with_source=args.with_source)
                print(f"{path.as_posix()}: {_count(len(records))}")
            _mention_hidden(data)
        elif args.command == "sqlite":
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
        elif args.command == "vscode":
            collections = {
                f"{which}.{name}" if len(stores) > 1 else name: collection
                for which, each in stores.items()
                for name, collection in each.collections.items()
            }
            files, report = plan_editor_files(collections, Path.cwd())
            if args.check:
                return _out_of_date(files, "vscode")
            write_editor_files(files)
            print("\n".join(report))
        elif args.command == "skill":
            skills = plan_skill(stores, store_path, args.store)
            if args.check:
                return _out_of_date(skills, "skill")
            write_skill(skills)
            print("\n".join(near(path) for path in skills) or "up to date")
        elif args.command == "log":
            history = log(store.collections[args.name], args.name, args.key)
            print("\n".join(history.lines))
            for note in history.notes:
                print(note, file=sys.stderr)
        elif args.command == "describe":
            print(describe(find_changes(store, args.since), args.note))
        else:
            print(commit(store, args.note))
    except (
        ChangesError,
        CollectionError,
        EditorError,
        FixError,
        MoveError,
        SkillError,
        SqliteError,
    ) as error:
        print(from_here(str(error)), file=sys.stderr)
        return 1
    return 0


def _out_of_date(files: Mapping[Path, str], command: str) -> int:
    for path in sorted(files):
        print(f"{near(path)}: out of date")
    print(f"run `fiche {command}` to update" if files else "up to date")
    return 1 if files else 0


def _add(store: Store, args: argparse.Namespace) -> int:
    ask = sys.stdin.isatty() and not args.no_input
    try:
        given = read_fields(store, args.name, args.values)
        addition = add(store, args.name, given, args.file, ask=ask)
        ((path, record),) = addition.added
        if ask and not args.dry_run:
            print(f"\n{show(record)}")
            if input(f"Add this to {near(path)}? (Y/n) ").strip().lower() not in ("", "y", "yes"):
                print("nothing was added")
                return 1
    except (EOFError, KeyboardInterrupt):
        print("\nnothing was added", file=sys.stderr)
        return 1
    collection = store.collections[args.name]
    if args.dry_run or collection.key is None:
        _apply(addition.changes, args.dry_run)
        return 0
    write(addition.changes)
    print(f"added {record[file_name(collection.model, collection.key)]} to {near(path)}")
    return 0


def _set(store: Store, args: argparse.Namespace) -> None:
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
    _apply(setting.changes, args.dry_run)
    for problem in setting.unused:
        print(f"after this, {problem}")


def _edit(server: EditServer, *, browser: bool) -> None:
    # Flushed, because a program that starts this one waits for the address
    print(f"{server.url}\nPress Ctrl+C to stop", flush=True)
    if browser:
        webbrowser.open(server.url)
    with server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print()


def _rename(store: Store, args: argparse.Namespace) -> int:
    renaming = plan_rename(store, args.name, args.old, args.new)
    for effect in renaming.linked:
        print(f"{effect.name} {effect.label}: {effect.reason}")
    if not renaming.linked:
        print(f"no other record refers to {args.old}")
    return _confirm(f"Rename {args.old} to {args.new}?", renaming.changes, args)


def _delete(store: Store, args: argparse.Namespace) -> int:
    if args.command == "delete":
        deletion = plan_delete(store, args.name, args.keys)
    else:
        deletion = plan_prune(store)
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
    question = f"Delete {_count(len(deletion.deleted))}"
    if deletion.cleared:
        question += f" and change {len(deletion.cleared)}"
    result = _confirm(f"{question}?", deletion.changes, args)
    if deletion.unused:
        print(f"not used by any record after this: {', '.join(deletion.unused)}")
        print("`fiche prune` would remove them")
    return 1 if deletion.left else result


def _confirm(question: str, changes: Sequence[Change], args: argparse.Namespace) -> int:
    if not args.dry_run and not args.yes:
        if not sys.stdin.isatty():
            print("nothing was changed, pass --yes to confirm", file=sys.stderr)
            return 1
        try:
            answer = input(f"{question} (y/N) ")
        except (EOFError, KeyboardInterrupt):
            answer = ""
        if answer.strip().lower() not in ("y", "yes"):
            print("nothing was changed")
            return 1
    _apply(changes, args.dry_run)
    return 0


def _import(store: Store, args: argparse.Namespace) -> None:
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
    _apply(addition.changes, args.dry_run)
    skipped = f", {addition.skipped} skipped as duplicates" if addition.skipped else ""
    print(f"{_count(len(addition.added))} {'to add' if args.dry_run else 'added'}{skipped}")
    if addition.ignored:
        print(f"left out, not in the model: {', '.join(addition.ignored)}")


def _convert(store: Store, store_path: Path, args: argparse.Namespace) -> None:
    conversion = plan_convert(
        store, args.name, to=args.to, into=args.into, drop_comments=args.drop_comments
    )
    _apply(conversion.changes, args.dry_run)
    print(f"{_count(conversion.records)} {'to convert' if args.dry_run else 'converted'}")
    if conversion.new_pattern is not None:
        pattern = f'the pattern of {args.name} to "{conversion.new_pattern}"'
        print(f"now set {pattern} in {store_path.as_posix()}")


def _mention_hidden(data: StoreData) -> None:
    """Say which fields hold asterisks now, or a site could show those as if they were the value."""
    for name, records in data.items():
        if hidden := records._hidden():
            print(f"{name}: {', '.join(hidden)} {'is' if len(hidden) == 1 else 'are'} hidden")


def _count(number: int, what: str = "record") -> str:
    return f"{number} {what}{'' if number == 1 else 's'}"


def _with_records(stores: Iterable[Store], files: Iterable[Path]) -> set[Path]:
    """The files that belong to a collection, resolved. An editor can pass any file it saves."""
    known = {p.resolve() for s in stores for c in s.collections.values() for p in c._paths()}
    return {path.resolve() for path in files} & known


def _summary(what: str, records: int, problems: int) -> str:
    if problems:
        return f"{_count(problems, 'problem')} found"
    return f"{what}, {_count(records)}, no problems"


def _short(problem: Problem) -> str:
    return from_here(str(replace(problem, path=Path(near(problem.path)))))


def _github(problem: Problem) -> str:
    """A workflow command, which GitHub shows as an annotation on the file."""

    def escape(text: str) -> str:
        return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")

    file = escape(near(problem.path)).replace(":", "%3A").replace(",", "%2C")
    line = f",line={problem.line}" if problem.line else ""
    message = f"{problem._place}: {problem.message}" if problem._place else problem.message
    message += f", {problem.hint}" if problem.hint else ""
    message = from_here(message)
    return f"::error file={file}{line}::{escape(message)}"


def _apply(changes: Sequence[Change], dry_run: bool) -> None:
    for change in changes:
        done = "added" if change.old is None else "removed" if change.new is None else "changed"
        print(from_here(change.diff()) if dry_run else f"{done} {near(change.path)}")
    if not dry_run:
        write(changes)


def _configured_store() -> str:
    config = Path("pyproject.toml")
    settings = tomllib.loads(config.read_text(encoding="utf-8")) if config.exists() else {}
    path = settings.get("tool", {}).get("fiche", {}).get("store")
    if not isinstance(path, str):
        # The same error as for a file that isn't there
        # ruff: ignore[type-check-without-type-error]
        raise ValueError(
            'pass --store FILE.py, or add this to pyproject.toml:\n[tool.fiche]\nstore = "FILE.py"'
        )
    return path


def _split(store: str) -> tuple[Path, str | None]:
    """The file, and the name of a store in it: "data.py:dev" is dev in data.py."""
    file, colon, name = store.rpartition(":")
    # The colon in C:\data.py is part of the path
    return (Path(file), name) if colon and name.isidentifier() else (Path(store), None)


def _which(path: Path, stores: Iterable[str]) -> str:
    names = list(stores)
    file = path.as_posix()
    return f"{file} has {' and '.join(names)}, choose one with --store {file}:{names[0]}"


def _load_stores(path: Path, chosen: str | None) -> dict[str, Store]:
    """Run a Python file and return its stores by name, or only the chosen one.

    Without any, there is one made of the file's collections.
    """
    spec = importlib.util.spec_from_file_location(path.stem, path)
    if spec is None or spec.loader is None or not path.is_file():
        raise ValueError(f"{path.as_posix()} is not a Python file")
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(path.resolve().parent))
    sys.modules[path.stem] = module
    sys.dont_write_bytecode = True  # checking shouldn't add files next to the data
    try:
        spec.loader.exec_module(module)
    except Exception as error:
        raise ValueError(_load_error(path, error)) from error

    loose = {k: v for k, v in vars(module).items() if isinstance(v, Collection)}
    stores = {k: v for k, v in vars(module).items() if isinstance(v, Store)}
    if chosen is not None and chosen not in stores:
        raise ValueError(f"{path.as_posix()} has no Store called {chosen}")
    if not stores:
        if not loose:
            raise ValueError(f"{path.as_posix()} defines no Store or Collection")
        return {"store": Store(**{k.lower(): v for k, v in loose.items()})}
    every = [c for store in stores.values() for c in store.collections.values()]
    for name, collection in loose.items():
        if not any(collection is c for c in every):
            raise ValueError(
                f"{path.as_posix()}: {name} is not in the Store, so it would not be checked"
            )
    models = [c.model for c in every]
    for name, value in vars(module).items():
        # A class that others extend is a base, and one from elsewhere can be there for its type
        if (
            isinstance(value, type)
            and issubclass(value, Record)
            and value.__module__ == module.__name__
            and not any(issubclass(model, value) for model in models)
        ):
            raise ValueError(
                f"{path.as_posix()}: {name} is not in a Store, so it would not be checked. "
                "Register it, or extend BaseModel if it's only a part of a record."
            )
    if chosen is not None:
        return {chosen: stores[chosen]}
    # A store with two names is still one store
    return {k: v for k, v in stores.items() if k == _first_name(stores, v)}


def _first_name(stores: Mapping[str, Store], store: Store) -> str:
    return next(name for name, other in stores.items() if other is store)


def _load_error(path: Path, error: Exception) -> str:
    """What went wrong in the user's own code, and where, without a traceback."""
    file, line = path, None
    folder = path.resolve().parent
    for frame, number in traceback.walk_tb(error.__traceback__):
        source = Path(frame.f_code.co_filename).resolve()
        ours = source.is_relative_to(Path(__file__).resolve().parent)
        if source.is_relative_to(folder) and "site-packages" not in source.parts and not ours:
            file, line = source, number
    text = str(error)
    if isinstance(error, SyntaxError) and error.filename:
        file, line, text = Path(error.filename), error.lineno, error.msg
    elif not isinstance(error, (ImportError, NameError, TypeError, ValueError)):
        text = f"{type(error).__name__}: {text}"
    if isinstance(error, ModuleNotFoundError):
        text += (
            "\nInstall it in the same environment as fiche. "
            "With uv, use `uv run fiche`, and not `uvx fiche`."
        )
    return f"{near(file)}{f', line {line}' if line else ''}: {text}"


if __name__ == "__main__":
    sys.exit(main())
