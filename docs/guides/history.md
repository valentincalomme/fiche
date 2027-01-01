---
example: false
---

# History of a record

When was this project finished, and what was it called before? Git knows, but it shows lines and not records. After you sort a file, `git blame` even names the wrong commit. `fiche log` reads the same history and compares records.

Take a collection with a [key](ids.md):

``` python title="projects.py"
--8<-- "tests/usage/guides/history/projects.py"
```

``` toml title="pyproject.toml"
--8<-- "tests/usage/guides/history/pyproject.toml"
```

``` yaml title="data/projects.yaml"
--8<-- "tests/usage/guides/history/step1/projects.yaml"
```

``` console
$ fiche commit
Add recipe-site to projects

projects:
+ recipe-site
```

Later, a project is added and the first one changes:

``` yaml title="data/projects.yaml"
--8<-- "tests/usage/guides/history/step2/projects.yaml"
```

``` console
$ fiche commit
Update projects: 1 added, 1 changed

projects:
+ garden-log
~ recipe-site
    name: Recipe site -> Recipes of the family
    status: planned -> active
```

Then the ID no longer fits, so you [rename](rename-delete.md) it:

``` console
$ fiche rename projects recipe-site family-recipes --yes
no other record refers to recipe-site
changed data/projects.yaml
$ fiche commit
Rename recipe-site to family-recipes in projects

projects:
recipe-site -> family-recipes
```

`fiche log` shows every commit in which the record changed, the latest first:

<img src="../assets/recordings/log.gif" alt="A terminal, where fiche log shows when a project was added, changed and renamed, each with its commit.">

``` console
$ fiche log projects family-recipes
2026-03-05  d40ba55  renamed from recipe-site
2026-03-03  c9a097d  name: Recipe site -> Recipes of the family
                     status: planned -> active
2026-03-02  e3f570e  added
```

The ID of a removed record works too. `git show` has the rest of a commit, such as who made it and why.

To see all records as they were on a date, [add the history to a database](../cookbook/sql.md#what-it-looked-like-on-a-date).

## What counts as a change

- **Commits, and nothing else.** `fiche describe` shows what you didn't commit yet.
- **A record in another place is the same record.** Sorting a file, or moving a record to another one, isn't shown.
- **A merged branch is one change,** made by the merge. Its own commits happened next to those of the current branch, and not after them.
- **Old records don't have to fit today's model.** If one doesn't, it's compared as it was written.
- **A record without an ID** in an old version is left out.
- **A new ID** is recognised if nothing else about the record changed in that commit. Otherwise, the history starts there.

## Where it stops

fiche looks for files that fit the pattern that the collection has now. After you [change the format or layout](convert.md), the history starts at that commit. `fiche log` then names the file that held the record before.

A version of a file that can't be read, for example because someone committed a mistake in YAML, is left out. fiche tells you so.

In CI, there is often only one commit to read. fiche stops with an error, because a history from there would be wrong. With actions/checkout, `fetch-depth: 0` gets all commits.
