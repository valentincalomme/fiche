"""What commands show and ask in the same way."""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

from fiche._fix import write
from fiche._paths import from_here, near

if TYPE_CHECKING:
    import argparse
    from collections.abc import Sequence

    from fiche._fix import Change


def apply(changes: Sequence[Change], dry_run: bool) -> None:
    for change in changes:
        done = "added" if change.old is None else "removed" if change.new is None else "changed"
        print(from_here(change.diff()) if dry_run else f"{done} {near(change.path)}")
    if not dry_run:
        write(changes)


def confirm(question: str, changes: Sequence[Change], args: argparse.Namespace) -> int:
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
    apply(changes, args.dry_run)
    return 0


def count(number: int, what: str = "record") -> str:
    return f"{number} {what}{'' if number == 1 else 's'}"
