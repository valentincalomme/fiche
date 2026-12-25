# Use the data in Python

``` pycon
>>> from cv import PROJECTS, store
>>> data = store.load()
>>> projects = data[PROJECTS]
```

`data["projects"]` gives the same records. With the collection itself, your type checker knows that they are projects.

A single collection can also be loaded without a store, with `PROJECTS.load()`. That doesn't check links.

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

## Changing records

Loading is one way. Changing a record in Python doesn't change its file. Use the [commands](../commands.md) or your editor for that.
