"""How paths look in messages.

They always have forward slashes, also on Windows. They work there too, GitHub needs them, and
the output of a command is then the same for everyone.
"""

from pathlib import Path


def near(path: Path) -> str:
    """The path from here, if it is below this folder."""
    here = Path.cwd().resolve()
    full = path.resolve()
    return (full.relative_to(here) if full.is_relative_to(here) else path).as_posix()


def from_here(text: str) -> str:
    """A message without this folder in front of its paths."""
    return text.replace(f"{Path.cwd().as_posix()}/", "")
