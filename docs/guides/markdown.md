# Markdown files

A Markdown file is one record, made of its front matter. Set `body` to get the text below it in a field:

``` python
@store.collection("notes/*.md", body="content")
class Note(Record):
    title: str
    published: date
    content: str
```

Without `body`, the text is ignored. A file without front matter is a record with only its text. Checks, links and fixes work as in other formats. Commands that change the front matter never touch the text.

To change the text itself, use your editor, [the page of `fiche edit`](edit.md), or [`fiche set`](rename-delete.md#change-a-field) with the name of the `body` field. The fields above it stay as they are.

## Require headings

`Headings` describes the headings that a text must have, in order:

``` python
@store.collection("notes/*.md", body="content")
class Note(Record):
    content: Annotated[str, Headings("# *", "*", "## What I learned")]
```

| Item | Stands for |
| --- | --- |
| `"## Result"` | Exactly this heading |
| `"## *"` | One heading of this level, with any text |
| `"*"` | Any number of other headings, or none |

``` markdown title="data/notes/pruning.md"
--8<-- "tests/usage/guides/markdown/data/notes/pruning.md"
```

``` console
$ fiche check
data/notes/pruning.md: front matter: content: '## What I learned' is missing
1 problem found
```

Headings inside code blocks and comments don't count. For rules about what a section contains, use a tool such as [mdschema](https://github.com/jackchuka/mdschema).

`Headings` works on any text field, not only on the body of a Markdown file.
