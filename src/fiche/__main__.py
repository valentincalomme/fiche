"""The `fiche` command."""

from __future__ import annotations

import argparse
import sys
from typing import TYPE_CHECKING

from fiche import __version__
from fiche._commands.base import Call, Command, UsageError
from fiche._commands.check import CHECK, POPULATE, SORT
from fiche._commands.files import CONVERT, EXPORT, IMPORT, SQLITE
from fiche._commands.git import COMMIT, DESCRIBE, LOG
from fiche._commands.records import ADD, DELETE, EDIT, PRUNE, RENAME, SET
from fiche._commands.setup import SKILL, VSCODE
from fiche._errors import FicheError
from fiche._load import configured_store, load_stores, split
from fiche._paths import from_here, near
from fiche._skill import GUIDE

if TYPE_CHECKING:
    from collections.abc import Sequence

# In the order of `fiche --help`
COMMANDS: tuple[Command, ...] = (
    CHECK,
    SORT,
    POPULATE,
    ADD,
    IMPORT,
    CONVERT,
    SET,
    EDIT,
    RENAME,
    DELETE,
    PRUNE,
    EXPORT,
    SQLITE,
    VSCODE,
    SKILL,
    LOG,
    DESCRIBE,
    COMMIT,
)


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
    for command in COMMANDS:
        command.add_to(commands)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run a command, and return 0 if all is well, 1 for problems or 2 for a wrong call."""
    parser = make_parser()
    args, rest = parser.parse_known_args(argv)
    command = next(command for command in COMMANDS if command.name == args.command)
    try:
        if rest:
            command.take_rest(args, rest)
        try:
            store_path, chosen = split(args.store or configured_store())
            stores = load_stores(store_path, chosen)
        except (OSError, TypeError, ValueError) as error:
            parser.error(str(error))
        return command.run(Call(args, stores, store_path))
    except UsageError as error:
        parser.error(str(error))
    except FicheError as error:
        print(from_here(str(error)), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
