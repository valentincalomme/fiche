# File formats

All formats are plain text, so Git shows changes line by line. The extension decides how a file is read, in upper or lower case. The encoding is UTF-8. The invisible mark that Excel puts at the start of a file is fine, and stays.

| Format | Files | Records | Nested data | Empty values | Comments |
| --- | --- | --- | --- | --- | --- |
| YAML | `.yaml`, `.yml` | A list, or a mapping for one record | Yes | `null` | Yes |
| TOML | `.toml` | `[[name]]` with `at="name"`. For one record, `[name]` or the whole file. | Yes | None, leave the field out | Yes |
| JSON | `.json` | A list, or an object for one record | Yes | `null` | No |
| JSON with comments | `.jsonc` | As in JSON | Yes | `null` | Yes |
| JSON Lines | `.jsonl` | One per line | Yes | `null` | No |
| CSV, TSV | `.csv`, `.tsv` | One per row, below a header | No | Same as leaving it out | No |
| Text | `.txt` | One per line | No | Not possible | No |
| Markdown | `.md`, `.markdown` | One per file, from its YAML front matter | Yes | `null` | Yes |

[Designing your data](../guides/design.md#formats) helps you choose.

## Details

### YAML

A file that is empty, or only has comments, has no records. You can create it now, and add the first record later.

Only plain data is read. Tags that create Python objects are refused.

A record can take over fields from another with an anchor and `<<`. Reading that works. Commands that change such a record may [refuse](../guides/problems.md#why-a-file-cant-be-changed).

YAML guesses types. An unquoted `no` becomes false, and `1.10` becomes the number 1.1. If your model asks for text, `check` reports such a value, and quotes solve it.

### CSV

- The first row names the fields. The separator is a comma, or a tab in `.tsv` files.
- Every value is text, and your model turns it into a number, date or other type.
- Empty lines are skipped, and a row can have fewer cells than the header.
- An empty cell counts as a field that was left out, so it gets its default.
- A list or nested model doesn't fit in a cell. Use another format for those.

### TOML

TOML has its own dates and numbers, so `started = 2026-02-01` needs no quotes. It has no empty value. Leave the field out instead.

### Text

- Each line is one value, for a class with exactly one field. The field can have any type that fits on a line.
- Empty lines and spaces around a value are ignored. There are no comments: a line that starts with `#` is a value too.
- To [import](../guides/add.md#many-records-from-another-file) a text file into a class with more fields, say which one the lines are for, such as `--map value=url`.

### JSON with comments

Commands can read these files. They can only change them if there are no comments or trailing commas.

### What isn't supported

For another text format, [write a class](../guides/custom-formats.md). Excel files and databases, because Git can't show what changed in them. Save a sheet as CSV and [import](../guides/add.md#many-records-from-another-file) it.

## What commands leave as it was

| | Sort, fix, rename, delete | Convert |
| --- | --- | --- |
| Comments | Kept, except those of a deleted record or value | Lost, only with `--drop-comments` |
| Quotes and spacing | Kept in records that don't change | New |
| Line endings | Kept | New |

If a file can't be changed safely, the command says why and changes nothing. That can happen with YAML anchors, YAML lists of records written inside `[ ]`, or a comment that would lose its place.
