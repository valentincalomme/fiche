---
date: 2027-01-02
slug: fiche-0-3
---

# fiche 0.3: forms, formats of your own, and faster YAML

fiche keeps data in files that you can edit by hand. Version 0.3 is about the moments when by hand isn't the easiest way, and about files that fiche didn't know yet.

<!-- more -->

## Edit everything in your browser

`fiche edit` opens a page on your own computer. In 0.2 it could change the fields of a record. Now it also has forms for new records, a button to delete one, and a large box for the text of a Markdown file.

It's still only another way to edit the files. Each save changes the lines that it has to and keeps your comments, so you review and commit the result as before. Before you delete something, the page lists what else would change, such as a project that refers to the skill that you remove. [Edit in your browser](../../guides/edit.md) shows all of it.

## Teach fiche a format

If your files have an extension that fiche doesn't know, you can register it. For a table with another separator, that is one line:

``` python
from fiche.formats import delimited, register

register(".psv", delimited("|"))
```

Every command then works with those files: checking, adding, sorting and converting. Formats that look like nothing else take a few small classes, which [Your own file format](../../guides/custom-formats.md) explains.

## Faster

YAML files are read and changed three to four times as fast, and `fiche prune` is about ten times faster in large collections.

## What building it taught

**A file is more than its data.** Most libraries that load a YAML file and save it again lose something: a comment, the quotes, the order of the fields. We tried two that are made to keep comments, and after sorting they put them above the wrong record. So fiche edits the text itself. It moves a record as a block, together with the comment above it, then reads the result back, and writes nothing if the records differ from what was meant.

**Small parts make a feature cheaper.** A format used to be code in several places. Now it's an object that holds other objects: one that parses, one that edits, one that writes. CSV and TSV only differ in the part that reads a table. Once that was true, letting you add your own format was mostly a matter of writing the guide.

## Update

``` sh
uv add "fiche>=0.3"
```

Nothing that worked in 0.2 should break. The [changelog](../changelog.md) has the full list, with the fixes.
