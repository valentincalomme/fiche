"""Instructions for AI agents, in the Agent Skills format."""

from __future__ import annotations

import inspect
import os
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Mapping

    from fiche._collection import Collection

NAME = "edit-data-files"
MARK = "<!-- Written by `fiche skill`. Run it again instead of editing this file. -->"
# The shared location, and the one that Claude Code reads.
FOLDERS = (".agents/skills", ".claude/skills")

TEMPLATE = """\
---
name: {name}
description: >-
  Add, change or remove records in this repository's data files. Use it before editing
  {files}, and to check that they are valid.
---

{mark}

# Edit data files

The data files below follow data models written in Python. `fiche check` decides
whether they are valid. Don't decide that by reading them.

## Steps

1. Read the model of the collection you will change. It is named in the table below.
2. Edit the data files. If the collection generates IDs, leave the ID of a new record out.
3. Run `{run} check --fix`. It sorts records and fills in what can be filled in.
4. If it exits with an error, correct each problem it prints and go back to step 3.
5. Finish only when it exits without errors. If you can't get there, say what is left.

## Rules

- Don't change a model, a collection's settings or the check to make the data pass. If the
  rules look wrong, ask.
- Don't invent a value for a required field. Ask for it.
- To change the ID of a record, run `{run} rename COLLECTION OLD NEW --yes`. It also changes
  every link to the record.
- To remove a record, run `{run} delete COLLECTION ID --dry-run`. If it shows that other
  records would change or go too, ask first. Then run it with `--yes`.

## Collections

They are defined in `{store}`.

| Collection | Files | Model | Rules |
| --- | --- | --- | --- |
{rows}
"""

# Letters for the names of the files. The whole description can have 1024.
LONGEST = 800


class SkillError(Exception):
    pass


def write_skill(collections: Mapping[str, Collection[Any]], store: Path, here: Path) -> list[Path]:
    """Write the skill to each folder where agents look for one."""
    run = "uv run fiche" if (here / "uv.lock").exists() else "fiche"
    patterns = {name: _pattern(c, here) for name, c in collections.items()}
    files = ", ".join(f"{name} ({pattern})" for name, pattern in patterns.items())
    text = TEMPLATE.format(
        name=NAME,
        files=files if len(files) < LONGEST else "a file that fiche manages",
        mark=MARK,
        run=run,
        store=_relative(store, here),
        rows="\n".join(
            f"| {name} | `{patterns[name]}` | {_model(c, here)} | {_rules(c)} |"
            for name, c in collections.items()
        ),
    )
    paths = [here / folder / NAME / "SKILL.md" for folder in FOLDERS]
    for path in paths:
        if path.exists() and MARK not in path.read_text(encoding="utf-8"):
            raise SkillError(
                f"{path.as_posix()} was not written by this command, so it was left alone"
            )
    for path in paths:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return paths


def _model(collection: Collection[Any], here: Path) -> str:
    model = collection.model
    return f"`{model.__name__}` in `{_relative(Path(inspect.getfile(model)), here)}`"


def _rules(collection: Collection[Any]) -> str:
    rules = []
    if collection.key is not None:
        generated = ", generated if left out" if collection.generate is not None else ""
        rules.append(f"`{collection.key}` is the ID{generated}")
    rules.extend(
        f"no repeated {' + '.join(f'`{f}`' for f in fields)}" for fields in collection.unique
    )
    if collection.unique_record:
        rules.append("no repeated records")
    if collection.at is not None:
        rules.append(f"records are under `{collection.at}`")
    if collection.body is not None:
        rules.append(f"the text below the front matter is `{collection.body}`")
    if collection.pattern.lower().endswith(".txt"):
        rules.append("each line is one value, without a field name")
    if collection.must_be_referenced:
        rules.append("another record must refer to each one")
    return "; ".join(rules)


def _pattern(collection: Collection[Any], here: Path) -> str:
    root = _relative(collection.root, here)
    return collection.pattern if root == "." else f"{root}/{collection.pattern}"


def _relative(path: Path, here: Path) -> str:
    return Path(os.path.relpath(path.resolve(), here.resolve())).as_posix()
