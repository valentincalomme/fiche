# Keep files tidy

`fiche check` reports files that aren't written the way their collection asks. `fiche check --fix` corrects them. `load()` accepts untidy files, so a file in the wrong order never breaks your site.

`check --fix` does three things and nothing else:

1. It sorts the records in each file, if the collection has `sort`.
2. It adds missing [IDs](ids.md), if the [`Key`](ids.md#generated-ids) can make them.
3. It writes defaults, if the collection has `populate_defaults`.

It never deletes a record or changes a value that you wrote.

## Sorting

<img src="../assets/recordings/tidy.gif" alt="A terminal, where fiche check --fix sorts a file with links by title, and each comment stays with its link.">

``` python
@store.collection("links/**/*.yaml", sort=["category", "title"])
class Link(Record):
    title: str
    category: str


@store.collection("projects/**/*.yaml", sort="-started")
class Project(Record):
    name: str
    started: date
```

A minus sign puts the highest or latest first. Text is sorted without regard to upper and lower case. Records where the field is empty go last. Each file is sorted on its own, and records never move to another file.

- Numbers and dates are sorted by their value, and an `Enum` as text.
- Records that are equal keep their order.
- A file with an invalid record isn't sorted until you correct that record. Other files are.

``` yaml title="data/links/python.yaml"
--8<-- "tests/usage/guides/tidy/data/links/python.yaml"
```

``` console
$ fiche check
data/links/python.yaml: not sorted by title (fixable)
1 problem found
$ fiche check --fix
changed data/links/python.yaml
5 collections, 10 records, no problems
$ cat data/links/python.yaml
# Links about Python

# The library behind the models
- title: Pydantic
  url: https://docs.pydantic.dev # version 2
  category: python
  tags: [validation]

- title: uv
  url: https://docs.astral.sh/uv/
  category: python
```

Comments move with their record. A comment directly above a record belongs to it. A comment about the whole file, such as the first line here, needs a blank line below it.

`fiche sort links` only sorts, and only that collection. To tidy one file and leave the others alone, name it: `fiche check --fix data/links/python.yaml`. Your editor can do that [each time you save](editor.md#tidy-a-file-when-you-save-it).

## Writing defaults

If you later change a default in the model, old records that rely on it change their meaning. To prevent that, write the defaults into the files:

``` python
@store.collection("links/**/*.yaml", populate_defaults=True)
class Link(Record):
    title: str
    tags: list[str] = []
```

`check --fix` then adds every missing default. To do it once, without the setting, use `populate`:

``` console
$ fiche populate links --dry-run
--- data/links/python.yaml
+++ data/links/python.yaml
@@ -9,3 +9,4 @@
 - title: uv
   url: https://docs.astral.sh/uv/
   category: python
+  tags: []
```

A default that differs each time, such as today's date, always has to be written down. Otherwise the record would change every time it's loaded.

``` python
class Entry(Record):
    text: str
    added: date = Field(default_factory=date.today)
```

Some defaults are never written:

- An empty value in CSV or TOML, because those formats can't show it
- The text below the front matter of a Markdown file

## How files are changed

`fiche` edits the text of the file, and leaves the rest as it was, including your quotes and spacing. Before writing, it reads the new text back and compares the records. If anything else would change, it refuses and writes nothing.

`--dry-run` shows the changes as a diff.
