# IDs and duplicates

A record doesn't need an ID. Decide what may not repeat, and set only that.

| You want | Write |
| --- | --- |
| An ID that you write yourself | `id: Annotated[str, Key()]` |
| An ID that is made if you leave it out | `id: Annotated[str, Key(slug("name"))]` |
| An ID that follows from the content | `id: Annotated[str, Key(content_hash("url"))]` |
| No ID, but no repeated URL | `url: Annotated[HttpUrl, Unique()]` |
| No ID, but no repeated combination | `@store.collection("pages.yaml", unique=["folder", "title"])` |
| No ID, and no identical records | `@store.collection("visits.csv", unique=True)` |
| No ID, and duplicates are fine | Nothing |

The last two are on the line that [registers the class](collections.md). `Annotated` comes from Python's `typing` module, and the rest from `fiche`.

A class has one `Key` at most, and the field can have any name. You need it if other records [refer](links.md) to these, or if you want to use `get`, `rename` or `delete`. Several fields can be `Unique`, and each one counts on its own.

- **An ID doesn't have to be text.** A number, a date or a fixed value works too. Two ways to write the same value, such as `1` and `"1"` for a number, are the same ID.
- **An empty ID is a missing one.** That matters in CSV, where the column is always there.
- **A type can carry the marker.** With `type Slug = Annotated[str, Key()]`, which needs Python 3.12, every class can write `id: Slug`.

## Duplicates

Values are compared across every file of the class:

``` yaml title="data/links/more.yaml"
--8<-- "tests/usage/guides/ids/data/links/more.yaml"
```

``` console
$ fiche check
data/links/python.yaml: record 1 (line 1): url: 'https://docs.pydantic.dev/' is already used in data/links/more.yaml, record 1
1 problem found
$ rm data/links/more.yaml
```

As in SQL, records in which one of the unique fields is empty are never duplicates.

## Generated IDs

| Setting | Gives | If it's taken |
| --- | --- | --- |
| `slug("name")` | `recipe-site` | `recipe-site-2` |
| `content_hash("url")` | 12 characters, the same for the same URL | Reported as a duplicate |
| `uuid()` | A random UUID | Doesn't happen |

`slug` and `content_hash` accept several fields. `content_hash("url", length=8)` gives shorter IDs.

An ID can only be made if the fields that it comes from are filled in. A slug also needs a letter or a digit, so a name such as `???` gives none.

A missing ID is a problem until it's written down. `check --fix` does that:

``` yaml title="data/projects/new.yaml"
--8<-- "tests/usage/guides/ids/data/projects/new.yaml"
```

``` console
$ fiche check
data/projects/new.yaml: record 1 (line 1): id: missing (fixable)
1 problem found
$ fiche check --fix
changed data/projects/new.yaml
5 collections, 11 records, no problems
$ head -n 2 data/projects/new.yaml
- id: garden-log
  name: Garden log
```

!!! note "A written ID stays"

    Changing the name later doesn't change the ID. Other records, your site's URLs and your Git history can rely on it. The same is true for a content hash. To change an ID on purpose, use [`fiche rename`](rename-delete.md).
