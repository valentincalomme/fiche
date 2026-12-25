# Python reference

Everything is imported from `fiche`. Names that start with an underscore may change at any time.

## `Collection`

``` python
Collection(Project, "projects/**/*.yaml", root="data", sort="-started")
```

| Argument | Default | Meaning |
| --- | --- | --- |
| `model` | | The Pydantic model that each record follows |
| `pattern` | | Which files hold the records, relative to `root`. A `Record` class can say this itself. |
| `root` | `"."` | The folder that paths are relative to |
| `key` | `None` | The field that identifies a record, if the model has no [`Key`](#key) |
| `unique` | `False` | A field, or a list of fields whose combination can't repeat, or `True` for the whole record. Adds to the fields that the model marks as [`Unique`](#unique). |
| `at` | `None` | The top-level entry that holds the records, in JSON, YAML and TOML |
| `body` | `None` | The field that gets the text below the front matter, in Markdown |
| `must_be_referenced` | `False` | Every record needs another record in the store that refers to it |
| `new_records` | `None` | The file for new records, or a path such as `"projects/{id}.yaml"` for one each |
| `generate` | `None` | How to make a missing key, if the model's `Key` doesn't say it: `slug`, `content_hash` or `uuid` |
| `sort` | `()` | One or more fields to sort each file by. `"-started"` reverses the order. |
| `populate_defaults` | `False` | Defaults have to be written in the files |

All arguments after `pattern` are given by name. It raises `TypeError` if `key` or `generate` contradicts the model.

| Method | Meaning |
| --- | --- |
| `load()` | Returns `Records`, or raises `CollectionError` |
| `check()` | Returns a list of `Problem`, also for untidy files |

A collection on its own can't check links. Use the store for that.

## `Store`

``` python
store = Store(projects=PROJECTS, skills=SKILLS)
```

Each argument names a collection. [`Record`](#record) classes go first and bring their own name: `Store(Book, projects=PROJECTS)`. It raises `TypeError` if a `Ref` points to a collection that isn't there or has no key.

| Member | Meaning |
| --- | --- |
| `load()` | Returns `StoreData`, or raises `CollectionError` |
| `check()` | Returns a list of `Problem` |
| `collections` | The collections by name |

## `StoreData`

What `Store.load()` returns.

| Member | Meaning |
| --- | --- |
| `data["projects"]` | The `Records` of a collection, by name |
| `data[PROJECTS]`, `data[Project]` | The same by collection or model, with the right type for your type checker |
| `items()` | Pairs of a name and its `Records` |
| `to_sqlite(path, with_source=False)` | Writes a [SQLite database](cookbook/sql.md) |

## `Record`

``` python
class Book(Record, name="books", files="data/books/*.yaml", sort="title"):
    title: str
```

A Pydantic model that says in its class arguments which files hold its records. See [Everything in one class](guides/record-classes.md).

## `Records`

A `list` of your model's instances.

| Method | Meaning |
| --- | --- |
| `get(key)` | The record with this key, or `KeyError` |
| `where(function, field=value, ...)` | The records that pass, as new `Records`. Both kinds of condition are optional. |
| `source(record)` | The `Source` of a record |
| `export(path, with_source=False)` | Writes a `.json` or `.jsonl` file |

## `Source`

Where a record was read from: `path`, and `position` such as `"line 3"` or `"record 2"`.

## `Key`

``` python
id: Annotated[str, Key(slug("name"))]
```

Marks the field that identifies a record. `Key()` is an ID that you always write yourself. With `slug`, `content_hash` or `uuid`, a missing one is made. A model has one `Key` at most. See [IDs and duplicates](guides/ids.md).

## `Unique`

``` python
url: Annotated[HttpUrl, Unique()]
```

Marks a field whose values can't repeat in the collection. Empty values don't count. For a combination of fields, use `unique` on the collection.

## `Ref`

``` python
skills: Annotated[list[str], Ref(Skill, on_delete="clear")] = []
```

Marks a field as holding keys of another model's records. Instead of a model, it can take [the name of a collection](guides/links.md#link-by-name). `on_delete` is `"restrict"` (default), `"cascade"` or `"clear"`. See [Rename and delete](guides/rename-delete.md#say-what-a-deletion-does).

## `slug`

`slug("name", ...)` makes an ID such as `recipe-site`. Accents are removed. A taken ID gets a number.

## `content_hash`

`content_hash("url", ..., length=12)` makes the same ID for the same values.

## `uuid`

`uuid()` makes a random ID.

## `Headings`

``` python
text: Annotated[str, Headings("# *", "*", "## Result")]
```

Requires a text to have these headings. See [Markdown files](guides/markdown.md#require-headings).

## `Problem`

| Attribute | Meaning |
| --- | --- |
| `path` | The file |
| `where` | `"line 3"`, `"record 2"`, or `""` for the whole file |
| `message` | What is wrong |
| `fixable` | Whether `check --fix` can solve it |

## `CollectionError`

Raised by `load()`. It's a `ValueError`, and `problems` holds every `Problem`.
