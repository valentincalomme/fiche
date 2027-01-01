"""Patterns for paths, and how paths look in messages.

In messages, they always have forward slashes, also on Windows. They work there too, GitHub
needs them, and the output of a command is then the same for everyone.
"""

import re
from pathlib import Path


def near(path: Path) -> str:
    """The path from here, if it is below this folder."""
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
