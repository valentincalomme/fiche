# IDs and duplicates

A record doesn't need an ID. Decide what may not repeat, and set only that.

| You want | On the model |
| --- | --- |
| An ID that you write yourself | `id: Annotated[str, Key()]` |
| An ID that is made if you leave it out | `id: Annotated[str, Key(slug("name"))]` |
| An ID that follows from the content | `id: Annotated[str, Key(content_hash("url"))]` |
| No ID, but no repeated URL | `url: Annotated[HttpUrl, Unique()]` |

`Annotated` comes from Python's `typing` module, and the rest from `fiche`.

| You want | On the collection |
| --- | --- |
| No ID, but no repeated combination | `unique=["folder", "title"]` |
| No ID, and no identical records | `unique=True` |
| No ID, and duplicates are fine | nothing |

A model has one `Key` at most, and the field can have any name. You need it if other records [refer](links.md) to these, or if you want to use `get`, `rename` or `delete`. Several fields can be `Unique`, and each one counts on its own.

## Duplicates

Values are compared across every file of the collection:

``` yaml title="data/links/more.yaml"
--8<-- "tests/usage/guides/ids/data/links/more.yaml"
```

``` console
$ fiche check
data/links/python.yaml: record 1: url: 'https://docs.pydantic.dev/' is already used in data/links/more.yaml, record 1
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

A missing ID is a problem until it's written down. `check --fix` does that:

``` yaml title="data/projects/new.yaml"
--8<-- "tests/usage/guides/ids/data/projects/new.yaml"
```

``` console
$ fiche check
data/projects/new.yaml: record 1: id: missing (fixable)
$ fiche check --fix
changed data/projects/new.yaml
$ head -n 2 data/projects/new.yaml
- id: garden-log
  name: Garden log
```

!!! note "A written ID stays"

    Changing the name later doesn't change the ID. Other records, your site's URLs and your Git history can rely on it. The same is true for a content hash. To change an ID on purpose, use [`fiche rename`](rename-delete.md).

## Rules on the collection

A collection can set the same rules by field name, for a model that you can't change or for a rule that only holds in one place:

``` python
from pydantic import BaseModel


class Country(BaseModel):  # imagine that this comes from another package
    code: str
    name: str


Collection(Country, "countries.csv", key="code", unique="name")
```

The two add up. A collection can make missing IDs for a model that has a plain `Key()`, or make another field unique. It can't contradict the model:

``` pycon
>>> from cv import Skill
>>> Collection(Skill, "skills.yaml", key="name")
Traceback (most recent call last):
    ...
TypeError: key is 'name', but the Key of Skill is 'id'
```
