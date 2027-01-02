"""Run the examples in the documentation, so that they can't go out of date.

Each page, except for the posts, runs in a folder of its own, with a copy of the example project
unless its front matter says `example: false`. From top to bottom:

- a block with title="path" writes that file. Its text comes from tests/usage, with the
  include syntax that the site uses too. In ../NAME, it goes to another repository, which the page
  can read from https://github.com/someone/NAME, or from https://NAME/.
- a `console` block runs its `$` lines and compares what they print
- a `pycon` block is a Python session, also compared
- a `python` block without a title has to run without errors. Its `store` is a new one, so
  that it can register a class that the example has too.

`uv run tests/docs.py` puts the real output into the console blocks. Check the diff after it.
"""

from __future__ import annotations

import contextlib
import doctest
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import UTC, datetime, timedelta
from itertools import count
from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml

from fiche import Store

if TYPE_CHECKING:
    from collections.abc import Generator

ROOT = Path(__file__).parent.parent
PAGES = sorted((ROOT / "docs").rglob("*.md"))
# A post describes fiche on one day, so its examples don't change with the code.
POSTS = sorted((ROOT / "docs/news/posts").glob("*.md"))
GUIDES = [page for page in PAGES if page not in POSTS]
INCLUDE = re.compile(r'--8<-- "([^"]+)"\n')
BLOCK = re.compile(r"^( *)``` ?(\w+)([^\n]*)\n(.*?)^\1```$", re.MULTILINE | re.DOTALL)
# So that a snippet doesn't have to repeat its imports.
PREAMBLE = """
from datetime import date
from typing import Annotated, Literal
from pydantic import BaseModel, Field, HttpUrl
from fiche import *
"""
GIT = {
    f"GIT_{who}_{what}": value
    for who in ("AUTHOR", "COMMITTER")
    for what, value in (("NAME", "Example"), ("EMAIL", "example@example.com"))
}

COMMIT = "git init -q -b main && git add -A && git commit -q --allow-empty -m Start"


def run_page(page: Path) -> str:
    """The page's text, with what its commands really print. Raises if other code fails."""
    text = page.read_text(encoding="utf-8")
    front = re.match(r"---\n(.*?)\n---\n", text, re.DOTALL)
    settings: dict[str, Any] = yaml.safe_load(front.group(1)) if front else {}
    with _project(example=settings.get("example", True)):
        names: dict[str, Any] = {}
        days = count(1)
        exec(PREAMBLE, names)
        if settings.get("example", True):
            exec("from cv import *", names)

        def run(match: re.Match[str]) -> str:
            indent, language, options, body = match.groups()
            code = re.sub(rf"^{indent}", "", body, flags=re.MULTILINE)
            title = re.search(r'title="([^"]+)"', options)
            line = text[: match.start()].count("\n") + 1
            if title:
                path = Path(title.group(1))
                path.parent.mkdir(parents=True, exist_ok=True)
                source = INCLUDE.fullmatch(code)
                if source is None:
                    raise ValueError(f"line {line}: {title.group(1)} should be in tests/usage")
                shutil.copyfile(ROOT / source.group(1), path)
                if path.parts[0] == "..":
                    _run(f"$ cd ../{path.parts[1]} && {COMMIT}", next(days))
            elif language == "console":
                commands = re.findall(r"^\$ .*(?:\\\n.*)*", code, re.MULTILINE)
                output = "".join(_run(c, next(days)) for c in commands)
                shown = re.sub(r"^(?=.)", indent, output, flags=re.MULTILINE)
                return f"{indent}``` {language}{options}\n{shown}{indent}```"
            elif language == "pycon":
                _run_session(code, names, f"{page.name}:{line}")
            elif language == "python":
                names["store"] = Store("data")
                # Not with the __future__ import of this file
                where = f"{page.name}:{line}"
                exec(compile(code, where, "exec", dont_inherit=True), names)
            return match.group()

        return BLOCK.sub(run, text)


@contextlib.contextmanager
def _project(*, example: bool) -> Generator[None]:
    before, path = Path.cwd(), list(sys.path)
    _forget_modules()
    sys.dont_write_bytecode = True
    with tempfile.TemporaryDirectory() as folder:
        try:
            here = Path(folder).resolve() / "cv"
            here.mkdir()
            if example:
                built = shutil.ignore_patterns("site", ".cache", ".venv", "__pycache__", "uv.lock")
                shutil.copytree(ROOT / "example", here, dirs_exist_ok=True, ignore=built)
            os.chdir(here)
            sys.path.insert(0, str(here))
            _run(f"$ {COMMIT}")
            yield
        finally:
            os.chdir(before)
            sys.path[:] = path
            _forget_modules()


def _forget_modules() -> None:
    """So that the next import reads the file of this page, and not one of another test."""
    names = ("countries", "cv", "data", "keys", "links", "people", "reading", "reports")
    for name in names:
        sys.modules.pop(name, None)


def _shell() -> str:
    """The pages have commands for sh. On Windows, that is the one that comes with Git."""
    if os.name != "nt":
        return "sh"
    core = subprocess.run(["git", "--exec-path"], check=True, capture_output=True, encoding="utf-8")
    # The answer is C:/Program Files/Git/mingw64/libexec/git-core
    return str(Path(core.stdout.strip()).parents[2] / "bin/bash.exe")


def _run(command: str, day: int = 0) -> str:
    """The command and its output, as a terminal shows them.

    Each command of a page runs a day later, so that the same commits always have the same dates
    and hashes.
    """
    scripts = Path(sys.executable).parent
    date = f"{datetime(2026, 3, 1, 12, tzinfo=UTC) + timedelta(days=day):%Y-%m-%dT%H:%M:%S%z}"
    done = subprocess.run(
        [_shell(), "-c", command.removeprefix("$ ")],
        env={
            **os.environ,
            **GIT,
            "GIT_AUTHOR_DATE": date,
            "GIT_COMMITTER_DATE": date,
            # Windows would have other line endings and another encoding
            "GIT_CONFIG_COUNT": "3",
            "GIT_CONFIG_KEY_0": "core.autocrlf",
            "GIT_CONFIG_VALUE_0": "false",
            # A signature would give the commits other hashes
            "GIT_CONFIG_KEY_1": "commit.gpgSign",
            "GIT_CONFIG_VALUE_1": "false",
            # The other repositories of a page are next to its own
            "GIT_CONFIG_KEY_2": f"url.{Path.cwd().parent.as_posix()}/.insteadOf",
            "GIT_CONFIG_VALUE_2": "https://github.com/someone/",
            "XDG_CACHE_HOME": str(Path.cwd().parent / "cache"),
            "LOCALAPPDATA": str(Path.cwd().parent / "cache"),
            "PYTHONUTF8": "1",
            "PYTHONPATH": str(ROOT / "tests/offline"),
            "PYTHONDONTWRITEBYTECODE": "1",
            "PATH": f"{scripts}{os.pathsep}{os.environ['PATH']}",
        },
        input="",  # DEVNULL counts as a terminal on Windows, so fiche would ask questions
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        encoding="utf-8",
        check=False,
    )
    output = re.sub(r"\bin \d+\.\d+s", "in 0.01s", done.stdout)  # how long it took
    return f"{command}\n{output}{'' if not output or output.endswith(chr(10)) else chr(10)}"


def _run_session(code: str, names: dict[str, Any], name: str) -> None:
    test = doctest.DocTestParser().get_doctest(code, names, name, name, 0)
    report: list[str] = []
    runner = doctest.DocTestRunner(optionflags=doctest.ELLIPSIS | doctest.NORMALIZE_WHITESPACE)
    runner.run(test, out=report.append, clear_globs=False)
    names.update(test.globs)
    if runner.failures:
        raise AssertionError("".join(report))


if __name__ == "__main__":
    for page in GUIDES:
        if not sys.argv[1:] or any(name in str(page) for name in sys.argv[1:]):
            try:
                page.write_text(run_page(page), encoding="utf-8")
            except Exception as error:
                print(f"{page.relative_to(ROOT)}: {type(error).__name__}: {error}")
