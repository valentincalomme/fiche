# Python reference

Everything is imported from `fiche`. Names that start with an underscore may change at any time.

## `Collection`

``` python
Collection(Project, "projects/**/*.yaml", root="data", key="id")
```

| Argument | Default | Meaning |
| --- | --- | --- |
| `model` | | The Pydantic model that each record follows |
| `pattern` | | Which files hold the records, relative to `root` |
| `root` | `"."` | The folder that paths are relative to |
| `key` | `None` | The field that identifies a record. Its values can't repeat. |
| `unique` | `False` | A field, or a list of fields whose combination can't repeat, or `True` for the whole record |
| `at` | `None` | The top-level entry that holds the records, in JSON, YAML and TOML |
| `body` | `None` | The field that gets the text below the front matter, in Markdown |
| `must_be_referenced` | `False` | Every record needs another record in the store that refers to it |
| `new_records` | `None` | The file for new records, or a path such as `"projects/{id}.yaml"` for one each |
| `generate` | `None` | How to make a missing key: `slug`, `content_hash` or `uuid` |
| `sort` | `()` | One or more fields to sort each file by. `"-started"` reverses the order. |
| `populate_defaults` | `False` | Defaults have to be written in the files |

All arguments after `pattern` are given by name.

| Method | Meaning |
| --- | --- |
| `load()` | Returns `Records`, or raises `CollectionError` |
| `check()` | Returns a list of `Problem`, also for untidy files |

A collection on its own can't check links. Use the store for that.

## `Store`

``` python
store = Store(projects=PROJECTS, skills=SKILLS)
```

Each argument names a collection. It raises `TypeError` if a `Ref` names a collection that isn't there or has no key.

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
| `data[PROJECTS]` | The same, with the right type for your type checker |
| `items()` | Pairs of a name and its `Records` |
| `to_sqlite(path, with_source=False)` | Writes a [SQLite database](cookbook/sql.md) |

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

## `Ref`

``` python
skills: Annotated[list[str], Ref("skills", on_delete="clear")] = []
```

Marks a field as holding keys of another collection. `on_delete` is `"restrict"` (default), `"cascade"` or `"clear"`. See [Rename and delete](guides/rename-delete.md#say-what-a-deletion-does).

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
