---
example: false
---

# Your own file format

fiche chooses [a format](../reference/formats.md) by the extension of a file. If yours isn't there, write a class for it and register it. Every command then works with it: checking, adding, changing, sorting and converting.

Put the class in the Python file with your store, or in a module that it imports.

## Another separator

A table whose cells are separated by something else than a comma or a tab only needs its separator:

``` python title="books.py"
--8<-- "tests/usage/guides/custom-formats/books.py"
```

``` text title="books.psv"
--8<-- "tests/usage/guides/custom-formats/books.psv"
```

``` console
$ fiche check --store books.py
1 collection, 2 records, no problems
$ fiche add books title=Emma author="Jane Austen" --store books.py
changed books.psv
$ cat books.psv
title|author
Dune|Frank Herbert
Emma|Jane Austen
Persuasion|Jane Austen
$ fiche convert books --to yaml --dry-run --store books.py
--- books.psv
+++ /dev/null
@@ -1,4 +0,0 @@
-title|author
-Dune|Frank Herbert
-Emma|Jane Austen
-Persuasion|Jane Austen
--- /dev/null
+++ books.yaml
@@ -0,0 +1,6 @@
+- title: Dune
+  author: Frank Herbert
+- title: Emma
+  author: Jane Austen
+- title: Persuasion
+  author: Jane Austen
3 records to convert
now set the pattern of books to "books.yaml" in books.py
```

## A record on each line

Extend `Lines`, and say how to read and write one line:

``` python title="reading.py"
--8<-- "tests/usage/guides/custom-formats/reading.py"
```

``` text title="finished.log"
--8<-- "tests/usage/guides/custom-formats/finished.log"
```

``` console
$ fiche add finished day=2026-12-01 title=Emma --store reading.py
changed finished.log
$ cat finished.log
2026-11-02 Dune
2026-12-01 Emma
2026-12-20 Persuasion
```

- **Raise a `ValueError`** if a line is wrong. `fiche check` shows it with the number of the line.
- **`read_line` returns the fields by their names.** `RawRecord` is the type of a mapping like that, and `Value` of anything else that a parser returns.
- **`typed = False`** says that every value is text, which your model still has to turn into a date or number.

## Any other format

Extend the first of these that fits:

| Class | For | Write |
| --- | --- | --- |
| `Delimited` | A table with a header | `delimiter` |
| `Lines` | A record on each line | `read_line`, `write_line` |
| `Rows` | Any other file that is always a list | `parse`, `change`, `append`, `arrange` |
| `Document` | A file that is one value, and can hold a list or one record | `load`, `change`, `dump_one`, `dump_list`, `append`, `arrange`, `add_fields` |
| `Format` | A file that always holds one record | `parse`, `change`, `dump_one` |

These two are for what only some formats can do. Extend them next to one of the above:

| Class | For | Write |
| --- | --- | --- |
| `FieldFormat` | Records that can get more fields, such as an ID that was missing. `Delimited` and `Document` are this already. | `add_fields` |
| `CommentFormat` | Comments, which `fiche convert` then doesn't lose without asking | `has_comments` |

There is also `ListFormat`, which `Rows` and `Document` extend. Use it directly for a format in which some files are a list, but that is no single value.

### Methods

| Method | What it does |
| --- | --- |
| `parse(text)` | Yields a `Found(position, line, raw)` for each record: where it is as text, such as `"line 3"`, its line number or `None`, and its fields |
| `change(text, changed)` | Replaces records. `changed` has the new fields of each, by its number from 0. |
| `add_fields(text, additions)` | Adds fields. `additions` has a mapping for each record, which can be empty. |
| `append(text, records)` | Adds records at the end. For `Rows`, `text` is empty if the file is new. |
| `arrange(text, order)` | Puts the records in the order of these numbers, and removes the others |
| `dump_one(record)`, `dump_list(records)` | Returns the text of a new file |
| `load(text)` | Returns the value of the whole file |
| `has_comments(text)` | Returns whether there are any |

Each one gets the whole text of a file, and those that change it return the new text. `self.at`, `self.body` and `self.strict` hold [the settings of the collection](collections.md#settings), and whether to refuse a field that is written twice.

Keep what doesn't change as it was. fiche reads the new text back before it writes anything. If a record differs from what was meant, the command stops, so a mistake in your class can't damage your data.

### Settings

| Setting | Default | Meaning |
| --- | --- | --- |
| `typed` | `True` | `False` if every value is text |
| `named` | `True` | `False` if a record is one value without a name, for a model with one field |
| `blanks` | `()` | Values that look the same as a field that was left out, such as `(None, "")` in CSV |
| `errors` | `()` | What your parser raises, apart from `ValueError` |
| `schemas` | `None` | `"json"`, `"yaml"` or `"toml"` if VS Code can check the files as one of those |

For a change that isn't possible, raise `fiche.formats.RewriteError` with the reason.

## Good to know

- An extension can have only one format, so you can't replace one that fiche has.
- Choose a format that [Git can show line by line](how-it-works.md). Otherwise nobody can review the changes.
