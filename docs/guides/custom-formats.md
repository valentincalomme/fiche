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

Write a `Line`, which reads and writes one line, and give it to `lines`:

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

A `Format` holds an object for each thing that fiche has to do with a file. This one is for files that each hold one record, with a field on each line:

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
# Met at the book club
name = Ann
city = Ghent
```

Each object extends a class from `fiche.formats`, and gets the objects that it needs itself. Here, the editor holds the writer. Every format needs these three:

| Part | Class | Methods |
| --- | --- | --- |
| `parser` | `Parser` | `parse(text)` yields a `Found(position, line, raw)` for each record: where it is as text, such as `"line 3"`, its line number or `None`, and its fields |
| `editor` | `Editor` | `change(text, changed)` replaces records. `changed` has the new fields of each, by its number from 0. |
| `writer` | `Writer` | `write(record)` returns the text of a new file with one record |

Leave out what your format can't do:

| Part | Class | Methods | Without it |
| --- | --- | --- | --- |
| `lists` | `ListEditor` | `write(records)` returns the text of a new file. `append(text, records)` adds records at the end. `arrange(text, order)` puts the records in the order of these numbers, and removes the others. | A file holds one record |
| `layout` | `Layout` | `holds_list(text)` returns whether this file holds a list. `other_entries(text)` returns the names of what is next to [the entry with the records](collections.md#settings). | All files are lists if there is `lists`, and hold nothing else |
| `fields` | `FieldAdder` | `add(text, additions)` adds fields, such as an ID that was missing. `additions` has a mapping for each record, which can be empty. | Records can't get more fields |
| `comments` | `CommentFinder` | `has_comments(text)` returns whether there are any | `fiche convert` doesn't warn that it loses comments |

`text` is the whole text of a file, and a method that changes it returns the new text. Keep what doesn't change as it was. fiche reads the new text back before it writes anything. If a record differs from what was meant, the command stops, so a mistake in your format can't damage your data.

For a change that isn't possible, raise `fiche.formats.RewriteError` with the reason.

### Parts that you can use again

- **`ListOfOne(lists)`** is a writer for a format that only has lists.
- **`DocumentParser(loader, at)` and `DocumentLayout(loader, at)`** are for files that are one value, as in JSON. Write a `Loader`, of which `load(text)` returns the value of the whole file.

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
