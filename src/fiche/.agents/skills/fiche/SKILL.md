---
name: fiche
description: >-
  How to use the Python package fiche, which checks records in YAML, TOML, JSON, CSV, text and
  Markdown files against Pydantic models. Use it before writing or changing a `Record`, a `Store`
  or a collection, before writing code that loads such records, and to set fiche up in a project.
---

# fiche

This guide belongs to the installed version of fiche. The [documentation](https://valentincalomme.github.io/fiche/) describes the newest one. If they differ, `fiche COMMAND --help` and `python -m pydoc fiche.Store` are right.

It is about models and code. For adding or changing records, use the skill `edit-data-files`, which `fiche skill` writes for a project.

## Set it up

Models go in a Python file, such as `data.py`:

```python
from datetime import date
from typing import Annotated, Literal

from pydantic import HttpUrl

from fiche import Key, Record, Ref, Store, Unique, slug

store = Store("data")


@store.collection("skills.yaml")
class Skill(Record):
    id: Annotated[str, Key()]
    name: str


@store.collection("projects/*.yaml", sort="-started", new_records="projects/{id}.yaml")
class Project(Record):
    id: Annotated[str, Key(slug("name"))]
    name: str
    status: Literal["planned", "active", "finished"]
    started: date
    url: Annotated[HttpUrl | None, Unique()] = None
    skills: Annotated[list[str], Ref(Skill)] = []
```

`pyproject.toml` says where they are:

```toml
[tool.fiche]
store = "data.py"
```

Write the records, such as `data/skills.yaml`. A pattern without any files is an error.

```yaml
- id: python
  name: Python
```

Then `fiche add projects name="Recipe site" status=active started=2026-02-01 skills=[python] --no-input` makes `data/projects/recipe-site.yaml`, and `fiche check` checks everything.

## Load the records

```python
from data import Project, store

data = store.load()
active = data[Project].where(status="active")
site = data[Project].get("recipe-site")
```

`load` raises `CollectionError` if anything is invalid, so don't check the data again. Don't read the files with `yaml` or `csv`, which skips the checks. For other programs, `fiche export FOLDER` writes JSON and `fiche sqlite FILE` a database. Both are made from the files, so never edit them.

## Rules for models

- Extend `Record` for what has its own files, and `BaseModel` for a part of a record.
- The decorator says where the files are, relative to the folder of the store. The model doesn't.
- A collection is called after its file or folder, here `skills` and `projects`. Commands take that name, and not the one of the class.
- `Key()` is an ID that people write, and `Key(slug("name"))` one that is made if it's missing. Leave IDs out if nothing refers to the record.
- `Unique()` is for a value that can't repeat, and `unique=["folder", "title"]` in the decorator for a combination.
- `Ref(Skill)` holds the ID of another record. Never copy the fields of that record.
- `on_delete` in `Ref` says what happens to the record when the other one is deleted: `"restrict"` refuses, `"clear"` removes the link, and `"cascade"` deletes the record too.
- Use the narrowest type that fits, and `Field(description=...)` where a name doesn't explain itself.
- For made-up data next to real data, use the same models: `dev = store.at("data/dev")`.
- To read data from another repository, use the same models: `theirs = store.at(Git("https://github.com/someone/blog", "data"))`. That is the latest data, and `tag="v1.2"` keeps one version. For a file at a web address, give one collection `root=File("https://example.com/rates.csv")`. To log in, add `connector=Http(headers={"Authorization": "Bearer ${RATES_TOKEN}"})`, which reads the environment variable. Never write a secret in the code. fiche never changes either, so don't copy the files.
- A password or token doesn't belong in these files.

## After changing a model

1. Run `fiche check`. A stricter model can make old records invalid.
2. Correct those records without making up values. Ask for what you don't know.
3. If the project has them, update the instructions for agents with `fiche skill`, and the suggestions for VS Code with `fiche vscode`.

## Read more

- [Models and files](https://valentincalomme.github.io/fiche/guides/collections/), with every setting
- [IDs](https://valentincalomme.github.io/fiche/guides/ids/) and [links](https://valentincalomme.github.io/fiche/guides/links/)
- [Data from another repository or website](https://valentincalomme.github.io/fiche/guides/sources/)
- [Changing a model](https://valentincalomme.github.io/fiche/cookbook/changing-model/) with records in it
- [A database for tests](https://valentincalomme.github.io/fiche/cookbook/test-database/)
- [Private data](https://valentincalomme.github.io/fiche/cookbook/private-data/)
- [Every message](https://valentincalomme.github.io/fiche/guides/problems/), and what to do about it
