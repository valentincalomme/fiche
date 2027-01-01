# Links between collections

Mark a field with `Ref` to say that it holds the key of a record of another class:

``` python
@store.collection("tasks.yaml")
class Task(Record):
    title: str
    project: Annotated[str, Ref(Project)]

```

The other class needs a [`Key`](ids.md), and has to be in the same `Store`.

## What can hold a link

| Field | Meaning |
| --- | --- |
| `Annotated[str, Ref(Project)]` | Exactly one |
| `Annotated[str, Ref(Project)] | None = None` | At most one |
| `Annotated[list[str], Ref(Skill)] = []` | Any number. Each item is a key. |

A set or a tuple works like a list. Links also work inside nested models, in the keys and values of a dictionary, and from a collection to itself.

## Link by name

`Ref("projects")` does the same with the `name` of the collection. You need it when the class can't be used:

- A record refers to others of its own kind, because the class doesn't exist yet while Python reads it.
- Two models refer to each other, so one of them isn't defined yet.
- [Several collections](plain-models.md#share-a-model) share the model. `Ref(Project)` is then an error, because it doesn't say which one.

## Broken links

<img src="../assets/recordings/links.gif" alt="A terminal, where fiche check reports a skill with a typo in its name, and suggests the right one.">

``` yaml title="data/projects/personal.yaml"
--8<-- "tests/usage/guides/links/data/projects/personal.yaml"
```

``` console
$ fiche check
data/projects/personal.yaml: record 1 (line 1): skills.1: 'cooking' is not in skills
data/skills.yaml: record 2 (line 3): id: 'markdown' is not used by any record
2 problems found
```

The first problem is the broken link. The second appears because nothing uses the skill `markdown` any more, and the example asks for that to be reported.

- If another key looks like the one you wrote, the message suggests it: `did you mean 'python'?`
- If a file of the other collection can't be read, links to it aren't judged. You only see the problem with that file.

## Records that must be used

``` python
@store.collection("skills.yaml", must_be_referenced=True)
class Skill(Record):
    id: Annotated[str, Key()]
    name: str
```

With `must_be_referenced`, every record needs at least one other record that refers to it. A record that only refers to itself doesn't count. These problems are held back while other records are invalid, since those might be the ones that use it.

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

What happens to a link when its target goes away is up to `on_delete`. See [Change and delete](rename-delete.md).
