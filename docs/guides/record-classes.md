# Everything in one class

If a model belongs to one set of files, it can say so itself. Use `Record` in place of Pydantic's `BaseModel`, and give the settings as class arguments:

``` python title="books.py"
--8<-- "tests/usage/guides/record-classes/books.py"
```

``` csv title="data/authors.csv"
--8<-- "tests/usage/guides/record-classes/data/authors.csv"
```

``` yaml title="data/books/fiction.yaml"
--8<-- "tests/usage/guides/record-classes/data/books/fiction.yaml"
```

The commands work the same, and the class finds its own records:

``` console
$ fiche check --store books.py
```

``` pycon
>>> from books import Book, store
>>> [book.title for book in store.load()[Book]]
['The Dispossessed']
```

Your editor knows that these are books.

## Class arguments

| Argument | Meaning |
| --- | --- |
| `name` | What the commands and messages call the collection. By default it's the name of the class, so `ReadingList` becomes `reading_list`. |
| `files` | Which files hold the records, relative to `root` |
| `root`, `unique`, `at`, `body`, `must_be_referenced`, `new_records`, `sort`, `populate_defaults` | The same as for a [`Collection`](../python-reference.md#collection) |
| `extra`, `frozen` and so on | Pydantic's own, which keep working |

The ID isn't one of them, because [`Key`](ids.md) marks it on its field. An argument that doesn't exist is an error when Python reads the class. Type checkers don't point it out.

## Shared settings

A subclass inherits the fields and the settings, except those about the files themselves: `name`, `files`, `at` and `new_records`. A class without `files` is only a base for others:

``` python
from typing import Annotated

from fiche import Key, Record, Store


class Entry(Record, root="data", extra="forbid"):
    id: Annotated[str, Key()]
    name: str


class Skill(Entry, name="skills", files="skills.yaml"): ...


class Language(Entry, name="languages", files="languages.yaml", sort="name"):
    level: str


store = Store(Skill, Language)
```

## When to use a collection instead

- **Several sets of files share a model,** such as current and archived projects. Give each one a `Collection`.
- **The model is used elsewhere,** and shouldn't know about files. A `BaseModel` with a `Collection` keeps the two apart.

You can mix both in one store, as in `Store(Author, Book, links=LINKS)`. A `Collection` can also take a `Record` class. What you give the collection then comes before what the class says, but rules about IDs and duplicates [add up](ids.md#rules-on-the-collection).
