---
example: false
---

# Prod and dev data

You may want the same kind of data twice: the real records, and a few that you can break while you work on your site. Both should follow the same rules.

`at` gives you the same store in another folder:

``` python title="links.py"
--8<-- "tests/usage/guides/stores/links.py"
```

`dev` has every collection of `prod`, also those registered later. The files are its own:

``` yaml title="data/prod/links.yaml"
--8<-- "tests/usage/guides/stores/data/prod/links.yaml"
```

``` yaml title="data/dev/links.yaml"
--8<-- "tests/usage/guides/stores/data/dev/links.yaml"
```

Your code chooses by using one or the other:

``` pycon
>>> from links import prod
>>> [link.title for link in prod.load()["links"]]
['Zensical']
```

## Which store a command uses

``` toml title="pyproject.toml"
--8<-- "tests/usage/guides/stores/pyproject.toml"
```

`fiche check` covers every store in the file, so a [git hook or a CI job](ci.md) can't miss one:

``` console
$ fiche check
data/dev/links.yaml: record 1 (line 1): url: Input should be a valid URL, relative URL without a base
1 problem found
```

`fiche vscode` and `fiche skill` cover all of them too. Every other command needs to know which one you mean, so that it never changes the wrong data:

``` console
$ fiche export build 2>&1 | tail -n 1
fiche: error: links.py has prod and dev, choose one with --store links.py:prod
$ fiche export build --store links.py:prod
build/links.json: 1 record
```

To save typing, put the name in `pyproject.toml`: `store = "links.py:dev"`. `fiche check` then only covers that store.

A second name for the same store, such as `store = prod`, doesn't count as another one.

!!! tip "Is a branch enough?"

    Git already lets you try a change to your data on a branch. A second store is for data that stays different, such as made-up records for tests.

## Pitfalls

- **One folder inside the other.** With `Store("data")` and `Store("data").at("data/dev")`, a pattern such as `**/*.yaml` also finds the dev files in prod. Put the folders side by side.
- **Links between stores.** A link only finds records in its own store. That store can have [a collection from another repository](other-repositories.md#link-to-records-elsewhere).
- **Collections that you gave to the store yourself,** as in `Store(links=LINKS)`. Each has a folder of its own, so `at` can't move them.
