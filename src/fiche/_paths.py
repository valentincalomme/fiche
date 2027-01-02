"""Patterns for paths, and how paths look in messages.

In messages, they always have forward slashes, also on Windows. They work there too, GitHub
needs them, and the output of a command is then the same for everyone.
"""

import os
import re
from pathlib import Path


def downloads() -> Path:
    """Where files from other repositories are kept on this computer."""
    # The usual places for what can be deleted at any time
    usual = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_CACHE_HOME")
    return Path(usual or Path.home() / ".cache") / "fiche" / "git"


def is_download(path: Path) -> bool:
    """Whether a file comes from another repository."""
    return path.is_relative_to(downloads())


def shown(path: Path) -> str:
    """The path as it was given, or where a file from another repository comes from."""
    if is_download(path):
        _, *parts = path.relative_to(downloads()).parts
        return Path(*parts).as_posix()
    return path.as_posix()


def near(path: Path) -> str:
    """The path from here, if it is below this folder."""
    if is_download(path):
        return shown(path)
    here = Path.cwd().resolve()
    full = path.resolve()
    return (full.relative_to(here) if full.is_relative_to(here) else path).as_posix()


def from_here(text: str) -> str:
    """A message without this folder in front of its paths."""
    return text.replace(f"{Path.cwd().as_posix()}/", "")


def matches(pattern: str, path: str) -> bool:
    """Whether a glob pattern matches a path, as Path.glob would."""
    regex = ""
    for part in re.split(r"(\*\*/|\*|\?|\[[^\]]+\])", pattern):
        if part == "**/":
            regex += "(?:.*/)?"
        elif part == "*":
            regex += "[^/]*"
        elif part == "?":
            regex += "[^/]"
        elif part.startswith("[") and part.endswith("]"):
            regex += part.replace("[!", "[^")
        else:
            regex += re.escape(part)
    return re.fullmatch(regex, path) is not None
