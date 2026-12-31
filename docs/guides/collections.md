# Models and files

A `Record` class describes one kind of record. Its fields say what a record looks like, and its class arguments say where the records are:

``` python
class Link(Record, name="links", files="data/links/**/*.yaml", sort="title"):
    title: str
    url: HttpUrl
```

All records of a class together are a collection. This page is about the settings. [Designing your data](design.md) helps you choose between them.

## Class arguments

| Argument | Meaning |
| --- | --- |
| `name` | What the commands and messages call the collection. By default it's the name of the class, so `ReadingList` becomes `reading_list`. |
| `files` | [Which files](#which-files-belong-to-a-class) hold the records |
| `root` | The folder that `files` is relative to |
| `sort`, `populate_defaults` | [How the files are kept](tidy.md) |
| `new_records` | [Where new records go](add.md#where-new-records-go) |
| `unique` | [What can't repeat](ids.md), for a combination of fields |
| `must_be_referenced` | [Every record has to be used](links.md#records-that-must-be-used) |
| `body` | The field for the text of a [Markdown file](markdown.md) |
| `at` | The [entry that holds the records](#records-under-a-heading-in-the-file) |
| `extra`, `frozen` and so on | Pydantic's own, which keep working |

An argument that doesn't exist is an error when Python reads the class. Type checkers don't point it out.

## Which files belong to a class

`files` is a pattern, relative to `root`:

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

A file that holds a list gives one record per item. A file that holds a single mapping is one record. You can mix both in one class, and [convert](convert.md) between them later.

``` yaml title="data/links/tools.yaml"
--8<-- "tests/usage/guides/collections/data/links/tools.yaml"
```

``` yaml title="data/links/fiche.yaml"
--8<-- "tests/usage/guides/collections/data/links/fiche.yaml"
```

``` pycon
>>> from cv import Link, store
>>> sorted(link.title for link in store.load()[Link])
['Pydantic', 'Ruff', 'Zensical', 'fiche', 'uv']
```

## One value per line

A list of links or e-mail addresses doesn't need field names. In a `.txt` file, each line is a record, and its text goes to the only field of the class:

``` text title="data/bookmarks.txt"
--8<-- "tests/usage/guides/collections/data/bookmarks.txt"
```

``` python
class Bookmark(Record, name="bookmarks", files="data/bookmarks.txt", sort="url"):
    url: Annotated[HttpUrl, Unique()]
```

``` pycon
>>> [str(bookmark.url) for bookmark in Store(Bookmark).load()[Bookmark]]
['https://docs.pydantic.dev/', 'https://zensical.org/']
```

If you want to add a title or a date later, [convert](convert.md) the file to YAML or CSV first, and then give the class its new field.

## Records under a heading in the file

If the records sit below a top-level entry, name it with `at`:

``` toml title="data/tools.toml"
--8<-- "tests/usage/guides/collections/data/tools.toml"
```

``` python
class Tool(Record, name="tools", files="data/tools.toml", at="tools"):
    id: Annotated[str, Key()]
    name: str
```

``` pycon
>>> Store(Tool).load()[Tool]
[Tool(id='ruff', name='Ruff')]
```

A TOML file with several records always needs this, because TOML has no list without a name.

## Stricter or looser models

A `Record` is a Pydantic model. Anything that Pydantic can do works, including nested models, validators and aliases.

- Use `extra="forbid"`, so that a misspelled field is an error. Pydantic ignores unknown fields by default.
- Give a field a `description`. It appears in your editor and in the [wizard](add.md).
- A field name in the files can differ from the one in Python. Use `Field(alias="from")` for names that Python doesn't allow.

``` python
class Trip(Record, files="trips.yaml", extra="forbid"):
    start: str = Field(alias="from", description="Where it began.")
```

## Shared settings

A class inherits the fields and settings of its parent, except those about the files themselves: `name`, `files`, `at` and `new_records`. A class without `files` is only a base for others:

``` python
class Entry(Record, root="data", extra="forbid"):
    id: Annotated[str, Key()]
    name: str


class Skill(Entry, name="skills", files="skills.yaml"): ...


class Language(Entry, name="languages", files="languages.yaml", sort="name"):
    level: str
```

## Several classes

Give all your classes to one `Store`. It checks them together, and allows [links](links.md) between them.

``` python
store = Store(Skill, Language)
```

The commands read the store from the Python file in `pyproject.toml`, or from `--store`:

``` toml
[tool.fiche]
store = "cv.py"
```

Without a `Store`, the commands use every class with `files` in that Python file.

Does a model come from elsewhere, or do two sets of files share one? See [Plain Pydantic models](plain-models.md).
