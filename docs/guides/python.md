# Use the data in Python

``` pycon
>>> from cv import Project, store
>>> data = store.load()
>>> projects = data[Project]
```

`data["projects"]` gives the same records. With the class itself, your editor and type checker know that they are projects.

## Find records

``` pycon
>>> projects.get("recipe-site").status
'active'
>>> [p.id for p in projects.where(status="finished")]
['photo-sorter']
>>> [p.id for p in projects.where(lambda p: p.started.year > 2025, status="active")]
['recipe-site']
```

- `get` raises `KeyError` if there is no such record.
- `where` takes field values, a function, or both, and gives records that you can filter again.
- `where` only accepts fields that the class has, so a typo is an error, and not an empty result.
- `Records` is a list, so `len`, `sorted`, loops and slices work.

``` pycon
>>> sorted(projects, key=lambda p: p.name)[0].name
'Photo sorter'
```

For joins and totals, use [SQL](../cookbook/sql.md).

## Where a record came from

``` pycon
>>> source = projects.source(projects.get("photo-sorter"))
>>> source.path.name, source.position
('personal.yaml', 'record 2')
```

This works for the records that `load` returned, and not for copies that you make of them.

## Handle problems

`load` raises a `CollectionError` that lists every problem in every file. `check` returns them instead.

``` yaml title="data/skills.yaml"
--8<-- "tests/usage/guides/python/data/skills.yaml"
```

``` pycon
>>> from fiche import CollectionError
>>> try:
...     store.load()
... except CollectionError as error:
...     for problem in error.problems:
...         print(problem.path.name, problem.where, problem.message)
skills.yaml record 1 name: Field required
>>> len(store.check())
1
```

`check` also reports [untidy](tidy.md) files, which `load` accepts.

## Secret values

Pydantic's `SecretStr` keeps a value out of logs and exports. Ask for the real value with `get_secret_value()`:

``` python title="keys.py"
--8<-- "tests/usage/guides/python/keys.py"
```

``` yaml title="data/keys.yaml"
--8<-- "tests/usage/guides/python/data/keys.yaml"
```

``` pycon
>>> from keys import ApiKey, store as key_store
>>> key = key_store.load()[ApiKey].get("weather")
>>> key.token
SecretStr('**********')
>>> key.token.get_secret_value()
'sunny-with-clouds'
```

`fiche export` and `fiche sqlite` write the asterisks too, and tell you which fields are hidden:

``` console
$ fiche export build/data --store keys.py
build/data/keys.json: 1 record
keys: token is hidden
```

- This also works for `SecretBytes` and `Secret`, and for secrets inside a list or a nested model.
- If your model has a serializer that writes the real value, exports have it too, and nothing says that it's hidden.
- The value is still readable in the file itself.

## Changing records

Loading is one way. Changing a record in Python doesn't change its file. Use the [commands](../reference/commands.md) or your editor for that.
