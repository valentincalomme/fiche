# Add and import records

## One record, with questions

`fiche add projects` asks for one field at a time:

<img src="../assets/recordings/add.gif" alt="A terminal, where fiche add asks for each field of a project, refuses a date that isn't one, and adds the record after a last question.">

As text, that is:

``` text
id (Enter to generate):
name: Garden log
  One sentence, shown on the projects page.
summary: What grew where.
  1) planned  2) active  3) finished
status: 2
started: soon
  Input should be a valid date or datetime, input is too short
started: 2026-03-01
  1) python  2) markdown
skills (separate with commas, optional): 1

id: garden-log
name: Garden log
summary: What grew where.
status: active
started: 2026-03-01
skills: [python]

Add this to data/projects/personal.yaml? (Y/n)
```

- Fields with fixed values and links show a list. Answer with the number or the text.
- A link with more than 20 possible targets only says how many there are. Type the key.
- Each answer is checked at once, and asked again if it doesn't fit.
- If the whole record has a problem, such as a URL that you already have, you go through the fields again. Press Enter to keep an answer.
- If the collection has several files, you first choose one, or type the name of a new one.
- Type a nested field as one line of YAML, such as `{city: Ghent, country: BE}`.
- The text of a [Markdown](markdown.md) file opens in your editor (`$VISUAL` or `$EDITOR`), with the required headings filled in.
- Press Ctrl+C to stop. Nothing is written before the last question.

## One record, without questions

Give fields as `field=value`. Fields that you leave out are still asked for in a terminal. In a script, or with `--no-input`, a missing required field is an error.

``` console
$ fiche add links title=Ruff url=https://docs.astral.sh/ruff/ category=python tags=linting,speed --file links/python.yaml
changed data/links/python.yaml
$ git diff
diff --git a/data/links/python.yaml b/data/links/python.yaml
index dd3cf95..251d146 100644
--- a/data/links/python.yaml
+++ b/data/links/python.yaml
@@ -2,6 +2,10 @@
   url: https://docs.pydantic.dev
   category: python
   tags: [validation]
+- title: Ruff
+  url: https://docs.astral.sh/ruff/
+  category: python
+  tags: [linting, speed]
 - title: uv
   url: https://docs.astral.sh/uv/
   category: python
```

### How to write a value

| Kind of field | Write |
| --- | --- |
| Text, number or date | The value: `title=Ruff`, `started=2026-03-01` |
| `bool` | `yes` or `no`, or `true` or `false` |
| List | Values with commas between them: `tags=linting,speed` |
| List with a comma in a value | A YAML list: `'tags=["fast, simple", speed]'` |
| Nested data | YAML on one line: `'client={city: Ghent}'` |
| Field with an [alias](collections.md#stricter-or-looser-models) | The name in the files: `from=Ghent` |

``` console
$ git checkout -q .
$ fiche add links title=Ruff url=https://docs.astral.sh/ruff/ category=python 'tags=["fast, simple", speed]' --file data/links/web.yaml --dry-run
--- data/links/web.yaml
+++ data/links/web.yaml
@@ -1,3 +1,7 @@
+- title: Ruff
+  url: https://docs.astral.sh/ruff/
+  category: python
+  tags: ['fast, simple', speed]
 - title: Zensical
   url: https://zensical.org
   category: web
```

The quotes around the whole argument are for your shell.

## Where new records go

If a collection has one file, new records go there. Otherwise, say where with `--file`, or choose a place for all new records:

``` python
@store.collection("links/**/*.yaml", new_records="links/inbox.yaml")
class Link(Record):
    title: str


@store.collection("projects/*.yaml", new_records="projects/{id}.yaml")
class Project(Record):
    id: Annotated[str, Key()]
```

The second form gives each record a file of its own, named after its ID. You can use any field in the name, if its value can be a file name.

- `--file` accepts a path from the folder of the store, such as `links/web.yaml`, or from where you are, such as `data/links/web.yaml`.
- In a collection with `sort`, a new record goes to its place in the order. Otherwise it goes to the end.
- In a CSV file, a field that has no column yet gets one.

## Many records, from another file

`fiche import` reads a file in any [supported format](../reference/formats.md), and adds its records in your own format.

<img src="../assets/recordings/import.gif" alt="A terminal, where fiche import adds one record of a CSV file to a YAML file, and skips a link that is there already.">

``` csv title="bookmarks.csv"
--8<-- "tests/usage/guides/add/bookmarks.csv"
```

``` console
$ git checkout -q .
$ fiche import links bookmarks.csv --file links/python.yaml --map Name=title --map Address=url --map Clicks=
nothing was added:
  bookmarks.csv: line 3: url: 'https://docs.astral.sh/uv/' is already used in data/links/python.yaml, record 2
```

`--map` renames a field, or leaves it out if nothing follows the `=`. The import stopped here because you already have the link to uv. Skip such records with `--on-duplicate skip`:

``` console
$ fiche import links bookmarks.csv --file links/python.yaml --map Name=title --map Address=url --map Clicks= --on-duplicate skip
changed data/links/python.yaml
1 record added, 1 skipped as duplicates
```

- `--at bookmarks` reads the records under a top-level entry of a JSON, YAML or TOML file.
- An import is all or nothing. One invalid record stops it.
- A field that the class doesn't have is an error until you map it. If the class has `extra="ignore"`, the import leaves such fields out and tells you which.
- Records that you already have can be skipped, but not updated.
- A Markdown file gives one record. The text below its front matter goes to the `body` of the collection.
- The lines of a `.txt` file have no field name. If your class has several fields, say which one they are for, such as `--map value=url`.

!!! warning "Importing the same file twice"

    Duplicates are found by `Key` and `Unique`. An ID made with `slug()` never collides, because it gets a number. If records may come in twice, also mark a field as `Unique()`, such as the URL.

## A new record that nothing uses yet

A collection with [`must_be_referenced`](links.md#records-that-must-be-used) accepts a new record, and `check` reports it until another record refers to it. Otherwise you could never add the first of two linked records.
