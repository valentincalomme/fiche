# A reading list

You save links as you find them, from your browser, your phone or a script. Saving should be quick, the same page shouldn't appear twice, and the list should stay readable.

## Model

``` python title="reading.py"
--8<-- "tests/usage/cookbook/reading-list/reading.py"
```

- `Unique()` on the URL is enough. A bookmark needs no ID, because nothing refers to it.
- `new_records` sends every new link to one file. You can move it to another file later, and nothing else changes.
- `added` has a default that differs each day, so fiche always writes it into the file.

``` yaml title="reading/python.yaml"
--8<-- "tests/usage/cookbook/reading-list/reading/python.yaml"
```

## Save a link

``` console
$ fiche add bookmarks --store reading.py url=https://zensical.org title=Zensical added=2026-03-01 --no-input
added reading/inbox.yaml
$ cat reading/inbox.yaml
- url: https://zensical.org
  title: Zensical
  added: 2026-03-01
```

Leave `added` out for today's date. A page that you already have is refused, whichever file it's in:

``` console
$ fiche add bookmarks --store reading.py url=https://docs.pydantic.dev title="Pydantic docs" --no-input
nothing was added:
  new record: url: 'https://docs.pydantic.dev/' is already used in reading/python.yaml, record 1
```

## Pitfalls

- **Expecting every spelling of a URL to match.** `https://example.com/a` and `https://example.com/a?ref=x` are different pages to fiche. Remove such parts with a validator on the model if you see them often.
- **Making a file per status.** Moving a link from `to-read.yaml` to `read.yaml` hides the status in a file name. A field can be checked, filtered and shown in a commit message.
