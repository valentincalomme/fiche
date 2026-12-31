# Markdown files

A Markdown file is one record, made of its front matter. Set `body` to get the text below it in a field:

``` python
@store.collection("notes/*.md", name="notes", body="content")
class Note(BaseModel):
    title: str
    published: date
    content: str
```

Without `body`, the text is ignored. Checks, links and fixes work as in other formats. Commands that change the front matter never touch the text.

## Require headings

`Headings` describes the headings that a text must have, in order:

``` python
@store.collection("notes/*.md", name="notes", body="content")
class Note(BaseModel):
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
```

Headings inside code blocks and comments don't count. For rules about what a section contains, use a tool such as [mdschema](https://github.com/jackchuka/mdschema).

`Headings` works on any text field, not only on the body of a Markdown file.
