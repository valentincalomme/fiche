# Links between collections

Mark a field with `Ref` to say that it holds the key of a record of another model:

``` python
class Task(BaseModel):
    title: str
    project: Annotated[str, Ref(Project)]


store = Store(
    projects=PROJECTS,
    skills=SKILLS,
    tasks=Collection(Task, "tasks.yaml", root="data"),
)
```

The other model needs a [`Key`](ids.md), and a collection in the same `Store`.

## What can hold a link

| Field | Meaning |
| --- | --- |
| `Annotated[str, Ref(Project)]` | Exactly one |
| `Annotated[str, Ref(Project)] | None = None` | At most one |
| `Annotated[list[str], Ref(Skill)] = []` | Any number. Each item is a key. |

Links also work inside nested models, in the values of a dictionary, and from a collection to itself.

## Link by name

`Ref("projects")` does the same with the name that the collection has in the `Store`. You need it when the class can't be used:

- A record refers to others of its own kind, because the class doesn't exist yet while Python reads it.
- Two models refer to each other, so one of them isn't defined yet.
- Several collections share the model. `Ref(Project)` is then an error, because it doesn't say which one.

## Broken links

``` yaml title="data/projects/personal.yaml"
--8<-- "tests/usage/guides/links/data/projects/personal.yaml"
```

``` console
$ fiche check
data/projects/personal.yaml: record 1: skills.1: 'cooking' is not in skills
data/skills.yaml: record 2: id: 'markdown' is not used by any record
```

The first problem is the broken link. The second appears because nothing uses the skill `markdown` any more, and the example asks for that to be reported.

## Records that must be used

``` python
SKILLS = Collection(Skill, "skills.yaml", root="data", must_be_referenced=True)
```

This is a setting of the collection and not of the model, because it depends on what else is in the store. With `must_be_referenced`, every record needs at least one other record that refers to it. A record that only refers to itself doesn't count. These problems are held back while other records are invalid, since those might be the ones that use it.

## Following a link

A link is stored as a plain key. Look the record up in the other collection:

``` console
$ git checkout -q .
```

``` pycon
>>> from cv import store
>>> data = store.load()
>>> project = data["projects"].get("recipe-site")
>>> [data["skills"].get(s).name for s in project.skills]
['Python', 'Markdown']
```

To find records in the other direction, use a condition:

``` pycon
>>> [p.name for p in data["projects"].where(lambda p: "python" in p.skills)]
['Recipe site', 'Photo sorter']
```

What happens to a link when its target goes away is up to `on_delete`. See [Rename and delete](rename-delete.md).
