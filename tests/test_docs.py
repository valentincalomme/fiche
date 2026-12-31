import argparse
import re
from pathlib import Path

import pytest

import fiche
from docs import INCLUDE, PAGES, ROOT, run_page
from fiche.__main__ import make_parser


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.relative_to(ROOT / "docs").as_posix())
def test_examples(page: Path) -> None:
    assert run_page(page) == page.read_text(encoding="utf-8")


def test_every_command_and_option_is_documented() -> None:
    text = (ROOT / "docs/reference/commands.md").read_text(encoding="utf-8")
    sections = dict(
        re.findall(r"^## `fiche (\w+)`\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    )
    (commands,) = (a for a in make_parser()._actions if isinstance(a, argparse._SubParsersAction))
    assert set(sections) == set(commands.choices)
    for name, command in commands.choices.items():
        options = {o for a in command._actions for o in a.option_strings if o.startswith("--")}
        documented = set(re.findall(r"^\| `(--[\w-]+)", sections[name], re.MULTILINE))
        assert documented == options - {"--help", "--store"}, name


def test_everything_public_is_documented() -> None:
    text = (ROOT / "docs/reference/python.md").read_text(encoding="utf-8")
    headings = set(re.findall(r"^## `(\w+)", text, re.MULTILINE))
    assert headings == set(fiche.__all__)


def test_links_between_pages() -> None:
    for page in [*PAGES, ROOT / "README.md"]:
        text = page.read_text(encoding="utf-8")
        for target in re.findall(r"\]\((?!https?:|#)([^)#]+)", text):
            assert (page.parent / target).exists(), f"{page.name}: {target}"


def test_every_usage_file_is_shown() -> None:
    shown = {name for page in PAGES for name in INCLUDE.findall(page.read_text(encoding="utf-8"))}
    files = (p for p in (ROOT / "tests/usage").rglob("*") if p.is_file())
    left_out = {"__pycache__", ".ruff.toml"}
    usage = {p.relative_to(ROOT).as_posix() for p in files if left_out.isdisjoint(p.parts)}
    assert usage == {name for name in shown if name.startswith("tests/usage/")}


def test_every_page_is_in_the_navigation() -> None:
    text = (ROOT / "zensical.toml").read_text(encoding="utf-8")
    for page in PAGES:
        assert f'"{page.relative_to(ROOT / "docs").as_posix()}"' in text, page
