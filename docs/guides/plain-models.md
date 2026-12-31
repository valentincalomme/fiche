# Models from elsewhere

`@store.collection` needs a line above the class. That doesn't suit every model:

- **Several sets of files share it,** such as the countries that you visited and those that you plan to.
- **You can't change it,** because it comes from another package.
- **It's used elsewhere** and shouldn't know about files.

`store.add` registers such a model from the outside. It doesn't have to be a `Record`: any Pydantic model works, also with `@store.collection`.

## Share a model

``` python title="countries.py"
--8<-- "tests/usage/guides/plain-models/countries.py"
```

``` csv title="data/visited.csv"
--8<-- "tests/usage/guides/plain-models/data/visited.csv"
```

``` csv title="data/planned.csv"
--8<-- "tests/usage/guides/plain-models/data/planned.csv"
```

``` console
$ fiche check --store countries.py
2 collections, 4 records, no problems
$ fiche delete planned IS --store countries.py --yes
delete planned IS (data/planned.csv)
changed data/planned.csv
```

``` pycon
>>> from countries import store
>>> [country.name for country in store.load()["visited"]]
['Belgium', 'Portugal']
```

`data[Country]` would be an error here, because two collections hold countries. For the same reason, a link [needs the name](links.md#link-by-name): `Ref("visited")`.

## Add rules to a model

`store.add` takes the same [settings](collections.md#settings) as `@store.collection`. Three of them are for a model that doesn't mark its own fields:

| Setting | Instead of |
| --- | --- |
| `key="code"` | [`Key()`](ids.md) on the field |
| `generate=slug("name")` | `Key(slug("name"))` |
| `unique="url"` | `Unique()` on the field |

If you can change the model, mark its fields. The rules then hold wherever it's used.

Both kinds of rules add up, but a setting can't contradict the model:

``` pycon
>>> from cv import Skill
>>> store.add(Skill, "skills.yaml", key="name")
Traceback (most recent call last):
    ...
TypeError: key is 'name', but the Key of Skill is 'id'
```

## One collection, without a store

A `Collection` reads files that don't belong with anything else, such as in a script:

``` pycon
>>> from fiche import Collection
>>> from countries import Country
>>> len(Collection(Country, "data/visited.csv").load())
2
```
