# Plain Pydantic models

A `Record` class knows its own files. That doesn't suit every model:

- **Several sets of files share it,** such as the countries that you visited and those that you plan to.
- **You can't change it,** because it comes from another package.
- **It's used elsewhere** and shouldn't know about files.

A `Collection` then connects a model to files from the outside.

## Connect a model to files

``` python title="countries.py"
--8<-- "tests/usage/guides/plain-models/countries.py"
```

``` csv title="data/visited.csv"
--8<-- "tests/usage/guides/plain-models/data/visited.csv"
```

``` csv title="data/planned.csv"
--8<-- "tests/usage/guides/plain-models/data/planned.csv"
```

The collection's name comes from the `Store`:

``` console
$ fiche check --store countries.py
$ fiche delete planned IS --store countries.py --yes
delete planned IS (data/planned.csv)
changed data/planned.csv
```

``` pycon
>>> from countries import store
>>> [country.name for country in store.load()["visited"]]
['Belgium', 'Portugal']
```

`data[Country]` would be an error here, because two collections hold countries. For the same reason, a [link](links.md#link-by-name) needs the name: `Ref("visited")`.

A `Collection` takes the same settings as a `Record` class. It also has `key`, `generate` and `unique`, which name fields that the model doesn't mark. If you can change the model, mark them there with [`Key` and `Unique`](ids.md), which also work in a `BaseModel`.

One store can hold both kinds: `Store(Project, Skill, visited=VISITED)`.

## Add rules to a class

A `Collection` can also start from a `Record` class. What you leave out comes from the class:

``` python
Collection(Certification, generate=slug("name"), unique="name")
```

Rules about IDs and duplicates add up. This collection makes missing IDs for a class that has a plain `Key()`, and doesn't allow a name to repeat. It can't contradict the class:

``` pycon
>>> Collection(Skill, key="name")
Traceback (most recent call last):
    ...
TypeError: key is 'name', but the Key of Skill is 'id'
```

Other settings, such as `sort`, replace those of the class.
