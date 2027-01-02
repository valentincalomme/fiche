"""Commands that look at all files, and tidy them."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING

from fiche._commands.arguments import DRY_RUN, Flag, Option, Words
from fiche._commands.base import Action, Call, Command, UsageError
from fiche._commands.output import apply, count
from fiche._fix import plan
from fiche._paths import from_here, is_download, near
from fiche._reader import Reader

if TYPE_CHECKING:
    from collections.abc import Collection, Iterable, Mapping

    from fiche._entry import Problem
    from fiche._store import Store


@dataclass(frozen=True)
class Result:
    """What a check found."""

    problems: Collection[Problem]
    scope: str  # what was checked, such as "2 collections"
    records: int  # how many of them that were


class Report(ABC):
    """Shows the result of a check."""

    @abstractmethod
    def show(self, result: Result) -> None:
        """Print it."""


class TextReport(Report):
    def show(self, result: Result) -> None:
        for problem in result.problems:
            print(from_here(str(replace(problem, path=Path(near(problem.path))))))
        if result.problems:
            print(f"{count(len(result.problems), 'problem')} found")
        else:
            print(f"{result.scope}, {count(result.records)}, no problems")


class GithubReport(Report):
    """Prints workflow commands, which GitHub shows as annotations on the files.

    There is no summary, because nobody reads it there.
    """

    def show(self, result: Result) -> None:
        for problem in result.problems:
            print(_annotation(problem))


class CheckFiles(Action):
    def __init__(self, reports: Mapping[str, Report]) -> None:
        self.reports = reports  # by the name of their --format

    def run(self, call: Call) -> int:
        args, stores = call.args, call.stores.values()
        if args.dry_run and not args.fix:
            raise UsageError("--dry-run goes with --fix")
        missing = [p.as_posix() for p in args.files if not p.is_file()]
        if missing:
            raise UsageError(f"no file called {', '.join(missing)}")
        if args.files:
            # Those of another repository didn't change, and this runs each time an editor saves
            stores = [store for store in stores if not store.is_remote]
        files = _with_records(stores, args.files) if args.files else None
        if args.fix:
            for each in stores:
                fixes = plan(each.collections, {"keys", "sort", "defaults"}, files)
                apply(fixes, args.dry_run)
        checked = [each._check(files) for each in stores]
        problems = [p for found, _ in checked for p in found]
        if files is None:
            scope = count(sum(len(s.collections) for s in stores), "collection")
        else:
            scope = count(len(files), "file")
        self.reports[args.format].show(Result(problems, scope, sum(n for _, n in checked)))
        return 1 if problems else 0


class Tidy(Action):
    """Does one part of what `fiche check --fix` does, also where no collection asks for it."""

    def __init__(self, part: str) -> None:
        self.part = part

    def run(self, call: Call) -> int:
        collections, names = call.store.collections, call.args.names
        unknown = [n for n in names if n not in collections]
        if unknown:
            raise UsageError(f"no collection called {', '.join(unknown)}")
        chosen = {n: c for n, c in collections.items() if n in names}
        apply(plan(chosen or collections, {self.part}), call.args.dry_run)
        return 0


def _with_records(stores: Iterable[Store], files: Iterable[Path]) -> set[Path]:
    """The files that belong to a collection, resolved. An editor can pass any file it saves."""
    own = [c for s in stores for c in s.collections.values() if not c.is_remote]
    known = {p.resolve() for c in own for p in Reader(c).paths()}
    return {path.resolve() for path in files} & known


def _annotation(problem: Problem) -> str:
    """A workflow command, which GitHub shows as an annotation on the file."""

    def escape(text: str) -> str:
        return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")

    if is_download(problem.path):
        # There is no such file in this pull request
        return f"::error::{escape(str(problem))}"
    file = escape(near(problem.path)).replace(":", "%3A").replace(",", "%2C")
    line = f",line={problem.line}" if problem.line else ""
    message = f"{problem._place}: {problem.message}" if problem._place else problem.message
    message += f", {problem.hint}" if problem.hint else ""
    message = from_here(message)
    return f"::error file={file}{line}::{escape(message)}"


REPORTS = {"text": TextReport(), "github": GithubReport()}
NAMES = Words("names", "collections (default: all)")

CHECK = Command(
    "check",
    "validate every file",
    CheckFiles(REPORTS),
    Words("files", "only change and report these files (default: all)", kind=Path, shown_as="file"),
    Flag("--fix", "sort, add missing IDs and write defaults where the collection asks for it"),
    Option(
        "--format",
        choices=list(REPORTS),
        default="text",
        about="github shows problems on the files in a pull request",
    ),
    DRY_RUN,
    every_store=True,
    only_reads=True,
)
SORT = Command("sort", "order the records in each file", Tidy("sort"), NAMES, DRY_RUN)
POPULATE = Command("populate", "write default values out", Tidy("populate"), NAMES, DRY_RUN)
