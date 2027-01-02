"""Instructions for AI agents, in the Agent Skills format."""

from __future__ import annotations

import inspect
import os
import shlex
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fiche._errors import FicheError
from fiche._files import find_format
from fiche._paths import near, shown

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from fiche._collection import Collection
    from fiche._store import Store

NAME = "edit-data-files"
MARK = "<!-- Written by `fiche skill`. Run it again instead of editing this file. -->"
# The shared location, and the one that Claude Code reads.
FOLDERS = (".agents/skills", ".claude/skills")

# Ships with the package, so that it always describes the installed version. The folder is where
# https://library-skills.io looks for the skills of a package.
GUIDE = Path(__file__).parent / ".agents/skills/fiche/SKILL.md"

TEMPLATE = """\
---
name: {name}
description: >-
  Add, change or remove records in this repository's data files. Use it before editing
  {files}, to check that they are valid, and before changing their models.
---

{mark}

# Edit data files

The data files below follow data models written in Python. `{check}` decides
whether they are valid. Don't decide that by reading them.

## Steps

1. Read the model of the collection you will change. It is named in the table below.
2. Edit the data files. If the collection generates IDs, leave the ID of a new record out.
3. Run `{check} --fix`. It sorts records and fills in what can be filled in.
4. If it exits with an error, correct each problem it prints and go back to step 3.
5. Finish only when it exits without errors. If you can't get there, say what is left.

## Rules

- Don't change a model, a collection's settings or the check to make the data pass. If the
  rules look wrong, ask.
- Don't invent a value for a required field. Ask for it.
- To change the ID of a record, run `{run} rename COLLECTION OLD NEW --yes{option}`. It also
  changes every link to the record.
- To remove a record, run `{run} delete COLLECTION ID --dry-run{option}`. If it shows that other
  records would change or go too, ask first. Then run it with `--yes` instead of `--dry-run`.
- If a file `is not UTF-8 text`, it may be encrypted and locked. Don't save it again. Ask for it
  to be unlocked.
- Don't copy values from an encrypted file to another file, a commit message or a pull request.

## Other commands

- `{run} add COLLECTION FIELD=VALUE --no-input{option}` adds a record, and
  `{run} set COLLECTION ID FIELD=VALUE{option}` changes one. Both take several fields, and
  write nothing if the result is invalid.
- `{run} log COLLECTION ID{option}` shows when a record changed, and how.
- `{run} commit -m "WHY"{option}` commits all changed data files, with a message that lists the
  records. Only use it when you are asked to commit.
- Don't run `{run} edit`. It opens a page for people, and doesn't stop by itself.

## Models and code

Before you change a model, or write code that loads these records, read the guide of the
installed version. The last line of `{run} --help` says where it is. After changing a model
or a collection, run `{again}` to update this file.

## Collections

They are defined in `{store}`.{choose}

{table}
"""

# Added if there are several stores, such as prod and dev.
CHOOSE = """ There are several stores with data of their own.
`{check}` covers all of them. The other commands need the one you mean, so put its option
from the table where it says `--store STORE`. If it isn't clear which one to change, ask."""

# Letters for the names of the files. The whole description can have 1024.
LONGEST = 800


class SkillError(FicheError):
    pass


def plan_skill(stores: Mapping[str, Store], file: Path, given: str | None) -> dict[Path, str]:
    """The skill for each folder where agents look for one, if it isn't there or is out of date.

    `given` is what the person passed as --store. The agent then has to do so too.
    """
    here = Path.cwd()
    several = len(stores) > 1
    run = "uv run fiche" if (here / "uv.lock").exists() else "fiche"
    given_option = f" --store {shlex.quote(given)}" if given else ""
    check = f"{run} check{given_option}"
    patterns = [_pattern(c, here) for s in stores.values() for c in s.collections.values()]
    names = [name for store in stores.values() for name in store.collections]
    files = ", ".join(f"{name} ({p})" for name, p in zip(names, patterns, strict=True))
    text = TEMPLATE.format(
        name=NAME,
        files=files if len(files) < LONGEST else "a file that fiche manages",
        mark=MARK,
        run=run,
        check=check,
        again=f"{run} skill{given_option}",
        option=" --store STORE" if several else given_option,
        store=_relative(file, here),
        choose=CHOOSE.format(check=check) if several else "",
        table=_table(stores, file, here),
    )
    paths = [here / folder / NAME / "SKILL.md" for folder in FOLDERS]
    _refuse_links(paths, here)
    changes = {}
    for path in paths:
        old = path.read_text(encoding="utf-8") if path.exists() else None
        if old is not None and MARK not in old:
            raise SkillError(f"{near(path)} was not written by this command, so it was left alone")
        if old != text:
            changes[path] = text
    return changes


def _refuse_links(paths: Sequence[Path], here: Path) -> None:
    """Writing through a link would change a file elsewhere, such as the skill of another project.

    One folder that links to the other is fine, and a way to have the skill only once.
    """
    own = {here.resolve() / path.relative_to(here) for path in paths}
    for path in paths:
        if path.resolve() not in own:
            parts = [*reversed(path.parents), path]
            link = next(p for p in parts if p.is_relative_to(here) and p.is_symlink())
            raise SkillError(
                f"{link.relative_to(here).as_posix()} is a link to another place, "
                "so nothing was changed"
            )


def write_skill(files: Mapping[Path, str]) -> None:
    for path, text in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def _table(stores: Mapping[str, Store], file: Path, here: Path) -> str:
    several = len(stores) > 1
    header = ["Collection", *(["Store"] if several else []), "Files", "Model", "Rules"]
    rows = [header, ["---"] * len(header)]
    for which, store in stores.items():
        option = [f"`--store {file.as_posix()}:{which}`"] if several else []
        rows.extend(
            [name, *option, f"`{_pattern(c, here)}`", _model(c, here), model_rules(c, here)]
            for name, c in store.collections.items()
        )
    return "\n".join(f"| {' | '.join(row)} |" for row in rows)


def _model(collection: Collection[Any], here: Path) -> str:
    model = collection.model
    return f"`{model.__name__}` in `{_relative(Path(inspect.getfile(model)), here)}`"


def model_rules(collection: Collection[Any], here: Path) -> str:
    rules = []
    if collection.is_remote:
        rules.append("these files are in another repository, so they can't be changed here")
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
    if collection.new_records is not None:
        rules.append(f"new records go in `{_below(collection, collection.new_records, here)}`")
    found = find_format(Path(collection.pattern))
    if found is not None and not found.named:
        rules.append("each line is one value, without a field name")
    if collection.must_be_referenced:
        rules.append("another record must refer to each one")
    return "; ".join(rules)


def _pattern(collection: Collection[Any], here: Path) -> str:
    if collection.is_remote:
        return f"{shown(collection.root)}/{collection.pattern}"
    return _below(collection, collection.pattern, here)


def _below(collection: Collection[Any], path: str, here: Path) -> str:
    root = _relative(collection.root, here)
    return path if root == "." else f"{root}/{path}"


def _relative(path: Path, here: Path) -> str:
    return Path(os.path.relpath(path.resolve(), here.resolve())).as_posix()
