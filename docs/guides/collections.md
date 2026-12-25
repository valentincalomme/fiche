# Models and files

A collection connects a Pydantic model to the files that hold its records.

``` python
LINKS = Collection(Link, "links/**/*.yaml", root="data")
```

This page is about the settings. [Designing your data](../design.md) helps you choose between them. If you'd rather not write a model and a collection, [put everything in one class](record-classes.md).

## Which files belong to a collection

The second argument is a pattern, relative to `root`:

| Pattern | Matches |
| --- | --- |
| `skills.yaml` | One file |
| `links/*.yaml` | Every YAML file directly in `links` |
| `links/**/*.yaml` | Those in subfolders too |
| `links/*` | Files of any format. All of them must be supported. |

`root` is the current folder by default. If your commands may run from elsewhere, base it on the Python file:

``` python
from pathlib import Path

DATA = Path("cv.py").parent / "data"  # in your own file: Path(__file__).parent / "data"
```

A pattern that matches nothing is reported as a problem, because it's usually a typo.

## One file, many files, or one file per record

A file that holds a list gives one record per item. A file that holds a single mapping is one record. You can mix both in one collection, and [convert](convert.md) between them later.

``` yaml title="data/links/tools.yaml"
--8<-- "tests/usage/guides/collections/data/links/tools.yaml"
```

``` yaml title="data/links/fiche.yaml"
--8<-- "tests/usage/guides/collections/data/links/fiche.yaml"
```

``` pycon
>>> from cv import LINKS
>>> sorted(link.title for link in LINKS.load())
['Pydantic', 'Ruff', 'Zensical', 'fiche', 'uv']
```

## Records under a heading in the file

If the records sit below a top-level entry, name it with `at`:

``` toml title="data/tools.toml"
--8<-- "tests/usage/guides/collections/data/tools.toml"
```

``` pycon
>>> TOOLS = Collection(Skill, "data/tools.toml", at="tools")
>>> TOOLS.load()
[Skill(id='ruff', name='Ruff')]
```

A TOML file with several records always needs this, because TOML has no list without a name.

## Stricter or looser models

Anything that Pydantic can do works, including nested models, validators and aliases.

- Use `extra="forbid"`, so that a misspelled field is an error. Pydantic ignores unknown fields by default.
- Give a field a `description`. It appears in your editor and in the [wizard](add.md).
- A field name in the files can differ from the one in Python. Use `Field(alias="from")` for names that Python doesn't allow.

``` python
class Trip(BaseModel, extra="forbid"):
    start: str = Field(alias="from", description="Where it began.")
```

## Several collections

Give all your collections to one `Store`. It names them, checks them together, and allows [links](links.md) between them.

``` python
store = Store(projects=PROJECTS, skills=SKILLS)
```

The commands read the store from the Python file in `pyproject.toml`, or from `--store`:

``` toml
[tool.fiche]
store = "cv.py"
```

A file with collections but no `Store` also works. The names are then those of the variables, in lower case. [`Record` classes](record-classes.md) keep their own names.
