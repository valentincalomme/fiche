# Python reference

Everything is imported from `fiche`. Names that start with an underscore may change at any time.

## `Record`

``` python
class Address(BaseModel, extra="forbid"):
    city: str


class Person(Record):
    name: str
    address: Address
```

The base class for your models. It does what a Pydantic `BaseModel` does, and takes the same settings. There are two differences:

- Unknown fields are an error. `extra="ignore"` as a class argument turns that off.
- The commands report a `Record` that isn't on a store.

A store also takes models that extend `BaseModel`.

## `Store`

``` python
store = Store("data")


@store.collection("books/*.yaml", sort="title")
class Book(Record):
    title: str
```

Takes the folder with the data, which is the current one by default, or one from [somewhere else](../guides/sources.md), such as [`Git`](#git) or [`File`](#file).

| Member | Meaning |
| --- | --- |
| `@collection(pattern, ...)` | Registers the class below it, and leaves the class as it is |
| `add(model, pattern, ...)` | Does the same for [a model from elsewhere](../guides/plain-models.md) |
| `at(folder)` | The [same store in another folder](../guides/stores.md), or [somewhere else](../guides/sources.md) |
| `load()` | Returns `StoreData`, or raises `CollectionError` |
| `check()` | Returns a list of `Problem` |
| `collections` | The collections by name |
| `path` | The folder with the data |
| `is_remote` | Whether all files come from somewhere else, so that they can only be read |

`collection` and `add` take these settings:

| Setting | Default | Meaning |
| --- | --- | --- |
| `pattern` | | Which files hold the records, relative to the folder of the store |
| `name` | From `pattern` | [What the collection is called](../guides/collections.md#the-name-of-a-collection), such as `links` for `links/*.yaml` |
| `root` | That of the store | Another folder for this collection, or one from [somewhere else](../guides/sources.md). A path is relative to the current folder. |
| `key` | `None` | The field that identifies a record, if the model has no [`Key`](#key) |
| `generate` | `None` | How to make a missing key, if the model's `Key` doesn't say it: `slug`, `content_hash` or `uuid` |
| `unique` | `()` | Fields whose combination can't repeat, or `True` for the whole record. It adds to the fields marked with [`Unique`](#unique). |
| `at` | `None` | The top-level entry that holds the records, in JSON, YAML and TOML |
| `body` | `None` | The field that gets the text below the front matter, in Markdown |
| `must_be_referenced` | `False` | Every record needs another record in the store that refers to it |
| `new_records` | `None` | The file for new records, or a path such as `"projects/{id}.yaml"` for one each |
| `sort` | `()` | One or more fields to sort each file by. `"-started"` reverses the order. |
| `populate_defaults` | `False` | Defaults have to be written in the files |

All settings after `pattern` are given by name. A wrong one raises `TypeError` at the class. A `Ref` to a collection that isn't there, or that has no key, does so when the store is first used. See [Models and files](../guides/collections.md).

## `Git`

``` python
theirs = store.at(Git("https://github.com/someone/blog-b", "data", tag="v1.2"))
```

A folder in [another Git repository](../guides/other-repositories.md), to use in place of a folder of your own. Its files are only read.

| Setting | Default | Meaning |
| --- | --- | --- |
| `url` | | The address that you would give to `git clone` |
| `folder` | `"."` | The folder in that repository |
| `branch` | The main one | Read the latest data of this branch |
| `tag` | `None` | Always read this tag |
| `rev` | `None` | Always read this commit, by its full ID |
| `max_age` | `None` | A `timedelta`. Don't look for newer data if that was done more recently. |

Choose at most one of `branch`, `tag` and `rev`. `path` is where the files are on this computer, and downloads them if needed.

## `File`

``` python
from datetime import timedelta

rates = File("https://example.com/rates.csv", max_age=timedelta(hours=12))
```

[A file at an address](../guides/sources.md#a-file-at-an-address), to use in place of a folder that only has this file.

| Setting | Default | Meaning |
| --- | --- | --- |
| `url` | | The address of the file |
| `connector` | `Http()` | How to reach it |
| `file` | The end of the address | What to call the file |
| `max_age` | `None` | A `timedelta`. Use the last download if it isn't older. |
| `sha256` | `None` | Accept only this content |

## `Http`

``` python
Http(headers={"Authorization": "Bearer ${RATES_TOKEN}"})
```

The [connector](../guides/private-sources.md#which-header) for websites. `headers` are sent along, with the values of environment variables in place of `${NAME}`. Write `$$` for a dollar sign.

## `Connector`

What `Http` extends, and [your own connector](../guides/private-sources.md#write-your-own-connector) too. It has one method, `read(address)`, which returns the content as bytes or raises an `OSError`.

## `Remote`

What `Git` and `File` extend, and [your own kind of place](../guides/sources.md#any-other-place) too. It has `identity`, `version()`, `name(version)`, `download(version, folder)`, `max_age` and `path`.

## `RemoteError`

Raised when the data is first needed, if files from somewhere else can't be read: there is no connection or access, or they aren't there.

## `StoreData`

What `Store.load()` returns.

| Member | Meaning |
| --- | --- |
| `data["projects"]` | The `Records` of a collection, by name |
| `data[Project]` | The same by class, with the right type for your type checker. A `Collection` works too. |
| `items()` | Pairs of a name and its `Records` |
| `to_sqlite(database, with_source=False, with_history=False)` | Writes a [SQLite database](../cookbook/sql.md) to a path, or adds the tables to an open connection. `with_history` adds [every version of each record](../cookbook/sql.md#what-it-looked-like-on-a-date). |

## `Records`

A `list` of your model's instances.

| Method | Meaning |
| --- | --- |
| `get(key)` | The record with this key, or `KeyError` |
| `where(function, field=value, ...)` | The records that pass, as new `Records`. Both kinds of condition are optional. |
| `source(record)` | The `Source` of a record |
| `export(path, with_source=False)` | Writes a `.json` or `.jsonl` file |

## `Source`

Where a record was read from: `path`, and `position` such as `"line 3"` or `"record 2"`. `line` is the number of the line where the record starts, or `None` in JSON, TOML and Markdown files.

## `Key`

``` python
id: Annotated[str, Key(slug("name"))]
```

Marks the field that identifies a record. `Key()` is an ID that you always write yourself. With `slug`, `content_hash` or `uuid`, a missing one is made. A model has one `Key` at most. See [IDs and duplicates](../guides/ids.md).

## `Unique`

``` python
url: Annotated[HttpUrl, Unique()]
```

Marks a field whose values can't repeat in the collection. Empty values don't count. For a combination of fields, use the setting `unique`.

## `Ref`

``` python
skills: Annotated[list[str], Ref(Skill, on_delete="clear")] = []
```

Marks a field as holding keys of another model's records. Instead of a model, it can take [the name of a collection](../guides/links.md#link-by-name). `on_delete` is `"restrict"` (default), `"cascade"` or `"clear"`. See [Change and delete](../guides/rename-delete.md#say-what-a-deletion-does).

## `slug`

`slug("name", ...)` makes an ID such as `recipe-site`. Accents are removed. A taken ID gets a number.

## `content_hash`

`content_hash("url", ..., length=12)` makes the same ID for the same values.

## `uuid`

`uuid()` makes a random ID.

## `Collection`

``` python
class Country(BaseModel):
    code: str
    name: str


VISITED = Collection(Country, "data/visited.csv", key="code")
```

One model with its files, on its own. Its settings are those of [`Store.collection`](#store), without `name`. The paths are relative to `root`, which is the current folder by default, and can be [`Git`](#git) or [`File`](#file).

| Method | Meaning |
| --- | --- |
| `load()` | Returns `Records`, or raises `CollectionError` |
| `check()` | Returns a list of `Problem`, also for untidy files |

A collection on its own can't check links. A store can, and takes collections by name: `Store(visited=VISITED)`. Such a store can't use `at`, because each collection has a folder of its own.

## `Headings`

``` python
text: Annotated[str, Headings("# *", "*", "## Result")]
```

Requires a text to have these headings. See [Markdown files](../guides/markdown.md#require-headings).

## `Problem`

| Attribute | Meaning |
| --- | --- |
| `path` | The file |
| `where` | `"line 3"`, `"record 2"`, or `""` for the whole file |
| `line` | The number of the line where the record starts. `None` for the whole file, and in JSON, TOML and Markdown files. |
| `message` | What is wrong |
| `fixable` | Whether `check --fix` can solve it |
| `hint` | For a broken link, the closest ID as a question, or `""` |

## `CollectionError`

Raised by `load()`. It's a `ValueError`, and `problems` holds every `Problem`.

## `__version__`

The version of fiche as text. `fiche --version` prints the same.

## File formats

`fiche.formats` has what you need for [a file format of your own](../guides/custom-formats.md).
