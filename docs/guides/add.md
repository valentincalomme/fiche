# Add and import records

## One record, with questions

`fiche add projects` asks for one field at a time:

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
- Each answer is checked at once, and asked again if it doesn't fit.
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

The second form gives each record a file of its own, named after its ID. You can use any field in the name.

## Many records, from another file

`fiche import` reads a file in any [supported format](../reference/formats.md), and adds its records in your own format.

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

!!! warning "Importing the same file twice"

    Duplicates are found by `Key` and `Unique`. An ID made with `slug()` never collides, because it gets a number. If records may come in twice, also mark a field as `Unique()`, such as the URL.

## A new record that nothing uses yet

A collection with [`must_be_referenced`](links.md#records-that-must-be-used) accepts a new record, and `check` reports it until another record refers to it. Otherwise you could never add the first of two linked records.
