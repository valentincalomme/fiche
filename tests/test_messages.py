"""Every message that fiche can show is explained in docs/guides/problems.md.

The messages come from the source, so a new one fails here until the page has it. The other way
around, a message that no longer exists has to leave the page.
"""

import ast
import re
from collections.abc import Iterable, Iterator
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
SOURCE = ROOT / "src/fiche"
# Calls that hold a message, next to everything that is raised
CALLS = {"Problem", "_refuse", "error", "problem_at"}
# Variables that hold one before it's raised or reported
NAMES = {"SHALLOW", "message"}
# Those of Pydantic, and those that the code puts together from single words
NOT_IN_THE_CODE = {
    "Extra inputs are not permitted",
    "Field required",
    "Input should be",
    "git commit:",
    "open http://127.0.0.1:8000/ instead",
    "problems found",
}


def texts(node: ast.AST) -> Iterator[list[str]]:
    """Each text in some code, as its fixed parts without the values that are filled in."""
    if isinstance(node, ast.JoinedStr):
        yield [str(v.value) for v in node.values if isinstance(v, ast.Constant)]
        for value in node.values:
            if isinstance(value, ast.FormattedValue):
                yield from texts(value.value)
    elif isinstance(node, ast.Constant) and isinstance(node.value, str):
        yield [node.value]
    else:
        for child in ast.iter_child_nodes(node):
            yield from texts(child)


def with_a_message(node: ast.AST) -> list[ast.expr]:
    """The code that makes a message, if this is a place where one is made."""
    if isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call):
        return node.exc.args
    if isinstance(node, ast.Call):
        name = getattr(node.func, "id", getattr(node.func, "attr", ""))
        return node.args if name in CALLS else []
    if isinstance(node, ast.Assign):
        names = {target.id for target in node.targets if isinstance(target, ast.Name)}
        return [node.value] if names & NAMES else []
    return []


def cleaned(parts: Iterable[str]) -> set[str]:
    """Without what is only there to put values together, such as ": "."""
    found = (part.strip(" :,.\n'\"") for part in parts)
    return {part for part in found if re.search(r"\w\W*\s\W*\w", part) or part == "(fixable)"}


CODE = [ast.parse(path.read_text(encoding="utf-8")) for path in SOURCE.rglob("*.py")]
SCRIPT = (SOURCE / "_page/page.js").read_text(encoding="utf-8")
# What the page says by itself, and not the server
ON_THE_PAGE = re.findall(r'(?:message: |say\()"([^"]+)"', SCRIPT)
# In the words that are always the same, of which the longest say enough
MESSAGES = cleaned(ON_THE_PAGE) | cleaned(
    max(parts, key=len, default="")
    for module in CODE
    for node in ast.walk(module)
    for code in with_a_message(node)
    for parts in texts(code)
)
EVERY_TEXT = cleaned(ON_THE_PAGE) | cleaned(
    part for module in CODE for parts in texts(module) for part in parts
)
PAGE = (ROOT / "docs/guides/problems.md").read_text(encoding="utf-8")
EXPLAINED = {
    shown
    for cell in re.findall(r"^\| `(.+?)` \|", PAGE, flags=re.MULTILINE)
    for shown in cell.split("`, `")
}


def is_about(shown: str, message: str) -> bool:
    return shown in message or message in shown


@pytest.mark.parametrize("message", sorted(MESSAGES))
def test_it_is_explained(message: str) -> None:
    assert any(is_about(shown, message) for shown in EXPLAINED), "add it to problems.md"


@pytest.mark.parametrize("shown", sorted(EXPLAINED - NOT_IN_THE_CODE))
def test_it_still_exists(shown: str) -> None:
    assert any(is_about(shown, text) for text in EVERY_TEXT), "remove it from problems.md"
