---
example: false
---

# Your own file format

fiche chooses [a format](../reference/formats.md) by the extension of a file. If yours isn't there, register one of your own. Every command then works with it: checking, adding, changing, sorting and converting.

Do that in the Python file with your store, or in a module that it imports.

## Another separator

A table whose cells are separated by something else than a comma or a tab only needs its separator. That is the line with `register`:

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

Write two functions, to read and to write one line, and make a format from them with `lines`:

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
- **`read` returns the fields by their names.** `RawRecord` is the type of a mapping like that, and `Value` of anything else that a parser returns.
- **`typed=False`** says that every value is text, which your model still has to turn into a date or number.

## Any other format

A `Format` is put together from functions, so there is no class to extend. This is a format for files that each hold one record, with a field on each line:

``` python title="cards.py"
--8<-- "tests/usage/guides/custom-formats/cards.py"
```

``` text title="cards/ann.card"
--8<-- "tests/usage/guides/custom-formats/cards/ann.card"
```

``` console
$ fiche set people Ann city=Ghent --store cards.py
changed cards/ann.card
$ cat cards/ann.card
name = Ann
city = Ghent
```

Each function gets the whole text of a file, and those that change it return the new text. Every format needs these three:

| Part | What it does |
| --- | --- |
| `parse(text)` | Yields a `Found(position, line, raw)` for each record: where it is as text, such as `"line 3"`, its line number or `None`, and its fields |
| `change(text, changed)` | Replaces records. `changed` has the new fields of each, by its number from 0. |
| `dump_one(record)` | Returns the text of a new file with one record |

Leave out what your format can't do:

| Part | What it does | Without it |
| --- | --- | --- |
| `lists` | The functions [for a list](#files-with-a-list) | A file holds one record |
| `add_fields(text, additions)` | Adds fields, such as an ID that was missing. `additions` has a mapping for each record, which can be empty. | Records can't get more fields |
| `has_comments(text)` | Returns whether there are any | `fiche convert` doesn't warn that it loses comments |
| `holds_list(text)` | Returns whether this file holds a list, if only some do | They all do, if there is `lists` |
| `other_entries(text)` | Returns the names of what is in the file next to [the entry with the records](collections.md#settings) | There is never anything else |

Keep what doesn't change as it was. fiche reads the new text back before it writes anything. If a record differs from what was meant, the command stops, so a mistake in your functions can't damage your data.

For a change that isn't possible, raise `fiche.formats.RewriteError` with the reason.

### Files with a list

`Lists` has three functions:

| Part | What it does |
| --- | --- |
| `dump(records)` | Returns the text of a new file |
| `append(text, records)` | Adds records at the end |
| `arrange(text, order)` | Puts the records in the order of these numbers, and removes the others |

If a file is one value, as in JSON, then `Document(load, at)` has `parse`, `holds_list` and `other_entries` for you. `load` is the function that reads the whole file.

### Properties

| Property | Default | Meaning |
| --- | --- | --- |
| `typed` | `True` | `False` if every value is text |
| `named` | `True` | `False` if a record is one value without a name, for a model with one field |
| `blanks` | `()` | Values that look the same as a field that was left out, such as `(None, "")` in CSV |
| `errors` | `()` | What your parser raises, apart from `ValueError` |
| `schemas` | `None` | `"json"`, `"yaml"` or `"toml"` if VS Code can check the files as one of those |

To change a part of a format that you have, such as what `lines` returns, use `dataclasses.replace`.

### Settings of the collection

If a format depends on the collection, register a function that takes `Settings` and returns a `Format`. `settings.at` and `settings.body` are [the settings of the collection](collections.md#settings). `settings.strict` says whether to refuse a field that is written twice.

## Good to know

- The last format that you register for an extension counts. So you can also replace one that fiche has.
- Choose a format that [Git can show line by line](how-it-works.md). Otherwise nobody can review the changes.
