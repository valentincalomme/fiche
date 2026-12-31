# Models and files

A class describes one kind of record, and a store says where the records are:

``` python
store = Store("data")


@store.collection("links/**/*.yaml", sort="title")
class Link(Record):
    title: str
    url: HttpUrl
```

A `Record` is a Pydantic model. The decorator only registers it, and leaves the class as it is. Its records together are a collection. This page is about the settings of a collection. [Designing your data](design.md) helps you choose between them.

## Settings

| Setting | Meaning |
| --- | --- |
| `pattern`, the first one | [Which files](#which-files-belong-to-a-class) hold the records |
| `name` | [What the commands and messages call the collection](#the-name-of-a-collection). You rarely need it. |
| `sort`, `populate_defaults` | [How the files are kept](tidy.md) |
| `new_records` | [Where new records go](add.md#where-new-records-go) |
| `unique` | [What can't repeat](ids.md), for a combination of fields |
| `must_be_referenced` | [Every record has to be used](links.md#records-that-must-be-used) |
| `body` | The field for the text of a [Markdown file](markdown.md) |
| `at` | The [entry that holds the records](#records-under-a-heading-in-the-file) |
| `key`, `generate` | [An ID for a model that doesn't mark one](plain-models.md) |

Those of Pydantic, such as `frozen=True`, go on the class.

## Which files belong to a class

The `pattern` is relative to the folder of the store:

| Pattern | Matches |
| --- | --- |
| `skills.yaml` | One file |
| `links/*.yaml` | Every YAML file directly in `links` |
| `links/**/*.yaml` | Those in subfolders too |
| `links/*` | Files of any format. All of them must be supported. |

The extension of each file decides how it's read, so one collection can hold several formats.

A relative folder starts from where you run the command. If your commands may run from elsewhere, base it on the Python file:

``` python
from pathlib import Path

store = Store(Path("cv.py").parent / "data")  # in your own file, write __file__ for "cv.py"
```

A pattern that matches nothing is reported as a problem, because it's usually a typo.

## The name of a collection

A collection is called after its file, or after its folder if there can be several files:

| Pattern | Name |
| --- | --- |
| `skills.yaml` | `skills` |
| `links/*.yaml` and `links/**/*.yaml` | `links` |
| `side-projects.yaml` | `side_projects`, so that templates and SQL can use it |
| `*.yaml` | That of the class: `reading_list` for `ReadingList` |

The name stays the same if you change the format, or split a file into a folder with the same name. If two collections would get the same name, such as `skills.yaml` and `old/skills.yaml`, you get an error. Then set `name` for one of them.

## One file, many files, or one file per record

A file that holds a list gives one record per item. A file that holds a single mapping is one record. You can mix both in one collection, and [convert](convert.md) between them later.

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
@store.collection("bookmarks.txt", sort="url")
class Bookmark(Record):
    url: Annotated[HttpUrl, Unique()]
```

``` pycon
>>> [str(bookmark.url) for bookmark in store.load()[Bookmark]]
['https://docs.pydantic.dev/', 'https://zensical.org/']
```

If you want to add a title or a date later, [convert](convert.md) the file to YAML or CSV first, and then give the class its new field.

## Records under a heading in the file

If the records sit below a top-level entry, name it with `at`:

``` toml title="data/tools.toml"
--8<-- "tests/usage/guides/collections/data/tools.toml"
```

``` python
@store.collection("tools.toml", at="tools")
class Tool(Record):
    id: Annotated[str, Key()]
    name: str
```

``` pycon
>>> store.load()[Tool]
[Tool(id='ruff', name='Ruff')]
```

A TOML file with several records always needs this, because TOML has no list without a name. If the entry holds a single mapping, such as `[tools]` in TOML, that is one record.

### Two collections in one file

Short lists that belong together can share a file, each with an entry of its own:

``` yaml title="data/shop.yaml"
--8<-- "tests/usage/guides/collections/data/shop.yaml"
```

``` python
@store.collection("shop.yaml", at="customers", name="customers")
class Customer(Record):
    id: Annotated[str, Key()]
    city: str


@store.collection("shop.yaml", at="orders", name="orders")
class Order(Record):
    id: Annotated[str, Key()]
    customer: Annotated[str, Ref(Customer)]
    item: str
```

``` pycon
>>> store.load()[Order][0].item
'Teapot'
```

Both need a `name`, because they would get the same one from the file. [`fiche convert`](convert.md) refuses such a file, because the other entry would be lost.

## Stricter or looser models

A `Record` does everything that a Pydantic `BaseModel` does, including nested models, validators and aliases.

- A field that the class doesn't have is an error, because it's usually a typo. To ignore such fields, write `class Trip(Record, extra="ignore")`.
- A nested `BaseModel` does ignore them, as always in Pydantic. Give it `extra="forbid"` to be as strict.
- Give a field a `description`. It appears in your editor and in the [wizard](add.md).
- A field name in the files can differ from the one in Python. Use `Field(alias="from")` for names that Python doesn't allow.

``` python
@store.collection("trips.yaml")
class Trip(Record):
    start: str = Field(alias="from", description="Where it began.")
```

``` yaml title="data/trips.yaml"
--8<-- "tests/usage/guides/collections/data/trips.yaml"
```

The files, the commands and your editor use the alias. Python, exports and the SQLite database use the name in the class:

``` pycon
>>> trips = store.load()[Trip]
>>> trips[0].start
'Ghent'
>>> trips.export("build/trips.json")
>>> print(Path("build/trips.json").read_text())
[
  {
    "start": "Ghent"
  }
]
```

## Shared fields

A class inherits the fields of its parent, and Pydantic's own settings. A parent that isn't registered is only a base for others:

``` python
class Entry(Record):
    id: Annotated[str, Key()]
    name: str


@store.collection("skills.yaml")
class Skill(Entry): ...


@store.collection("languages.yaml", sort="name")
class Language(Entry):
    level: str
```

## Several classes

Classes on the same store are checked together, and can have [links](links.md) between them.

The commands read the store from the Python file in `pyproject.toml`, or from `--store`:

``` toml
[tool.fiche]
store = "cv.py"
```

A `Record` in that file that isn't on a store is an error, so that you can't forget one. For a part of a record, such as an address in a nested field, extend Pydantic's `BaseModel` instead.

Are your classes in several files? Python then has to import each of them, or their collections are missing. Import them in the file that the commands read.

Does a model come from elsewhere, or do two sets of files share one? See [Models from elsewhere](plain-models.md). Do you have the same data twice, such as real and test data? See [Prod and dev data](stores.md).
