# Python reference

Everything is imported from `fiche`. Names that start with an underscore may change at any time.

## `Record`

``` python
class Book(Record, name="books", files="data/books/*.yaml", sort="title"):
    title: str
```

A Pydantic model that also says which files hold its records. All arguments are optional, but a class without `files` can only be a base for others.

| Class argument | Default | Meaning |
| --- | --- | --- |
| `name` | The name of the class | What the collection is called: `reading_list` for `ReadingList` |
| `files` | | Which files hold the records, relative to `root` |
| `root` | `"."` | The folder that paths are relative to |
| `unique` | `False` | Fields whose combination can't repeat, or `True` for the whole record. For one field, use [`Unique`](#unique). |
| `at` | `None` | The top-level entry that holds the records, in JSON, YAML and TOML |
| `body` | `None` | The field that gets the text below the front matter, in Markdown |
| `must_be_referenced` | `False` | Every record needs another record in the store that refers to it |
| `new_records` | `None` | The file for new records, or a path such as `"projects/{id}.yaml"` for one each |
| `sort` | `()` | One or more fields to sort each file by. `"-started"` reverses the order. |
| `populate_defaults` | `False` | Defaults have to be written in the files |

Pydantic's own arguments, such as `extra="forbid"`, work too. A subclass inherits everything except `name`, `files`, `at` and `new_records`. See [Models and files](../guides/collections.md).

## `Store`

``` python
store = Store(Project, Skill)
```

Takes `Record` classes. A [`Collection`](#collection) needs a name: `Store(Project, visited=VISITED)`. It raises `TypeError` if a `Ref` points to a collection that isn't there or has no key.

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
| `data[Project]` | The same by class, with the right type for your type checker. A `Collection` works too. |
| `items()` | Pairs of a name and its `Records` |
| `to_sqlite(path, with_source=False)` | Writes a [SQLite database](../cookbook/sql.md) |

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

Marks the field that identifies a record. `Key()` is an ID that you always write yourself. With `slug`, `content_hash` or `uuid`, a missing one is made. A model has one `Key` at most. See [IDs and duplicates](../guides/ids.md).

## `Unique`

``` python
url: Annotated[HttpUrl, Unique()]
```

Marks a field whose values can't repeat in the collection. Empty values don't count. For a combination of fields, use `unique` on the class.

## `Ref`

``` python
skills: Annotated[list[str], Ref(Skill, on_delete="clear")] = []
```

Marks a field as holding keys of another model's records. Instead of a model, it can take [the name of a collection](../guides/links.md#link-by-name). `on_delete` is `"restrict"` (default), `"cascade"` or `"clear"`. See [Rename and delete](../guides/rename-delete.md#say-what-a-deletion-does).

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


Collection(Country, "data/visited.csv", key="code")
```

Connects a [plain Pydantic model](../guides/plain-models.md) to files. It takes the class arguments of a `Record` except `name` and `files`, and these:

| Argument | Default | Meaning |
| --- | --- | --- |
| `model` | | The model that each record follows |
| `pattern` | `files` of a `Record` | Which files hold the records, relative to `root` |
| `key` | `None` | The field that identifies a record, if the model has no [`Key`](#key) |
| `generate` | `None` | How to make a missing key, if the model's `Key` doesn't say it: `slug`, `content_hash` or `uuid` |

All arguments after `pattern` are given by name. `unique` adds to the fields that the model marks. It raises `TypeError` if `key` or `generate` contradicts the model.

| Method | Meaning |
| --- | --- |
| `load()` | Returns `Records`, or raises `CollectionError` |
| `check()` | Returns a list of `Problem`, also for untidy files |

A collection on its own can't check links. Use the store for that.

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
| `message` | What is wrong |
| `fixable` | Whether `check --fix` can solve it |
| `hint` | For a broken link, the closest ID as a question, or `""` |

## `CollectionError`

Raised by `load()`. It's a `ValueError`, and `problems` holds every `Problem`.

## `__version__`

The version of fiche as text. `fiche --version` prints the same.
