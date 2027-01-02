---
example: false
---

# Quick start

Two small pieces give you checked data: a class that describes a record, and a file. Everything else in fiche builds on them, and you can add it when you need it.

You need Python 3.11 or later.

``` sh
uv add fiche
```

`pip install fiche` works too.

## Describe a record

``` python title="data.py"
--8<-- "tests/usage/quickstart/data.py"
```

The class says what a record looks like. A `Record` is a [Pydantic](https://docs.pydantic.dev) model, so all of its types and validators work, and a misspelled field is an error. The line above it registers the class on the `store`, and says which files hold such records. `Unique()` says that a URL can't appear twice.

## Write some

``` yaml title="links.yaml"
--8<-- "tests/usage/quickstart/step1/links.yaml"
```

## Check it

``` toml title="pyproject.toml"
--8<-- "tests/usage/quickstart/pyproject.toml"
```

``` console
$ fiche check
links.yaml: record 2 (line 4): url: Input should be a valid URL, relative URL without a base
1 problem found
```

The second link has no `https://`. Correct it, and check again:

``` yaml title="links.yaml"
--8<-- "tests/usage/quickstart/step2/links.yaml"
```

``` console
$ fiche check
1 collection, 2 records, no problems
```

## Use it

In Python, the records are instances of your model:

``` pycon
>>> from data import store
>>> links = store.load()["links"]
>>> [link.title for link in links.where(lambda link: "static-site" in link.tags)]
['Zensical']
```

Anything else can read JSON:

``` console
$ fiche export build
build/links.json: 2 records
```

## When you need more

That is all fiche asks for. The rest is there for when a question comes up:

- **Can my editor help?** `fiche vscode` sets up suggestions and errors: [Suggestions in VS Code](../guides/editor.md).
- **Can one record refer to another?** Declare it, and broken links are reported: [Links between collections](../guides/links.md).
- **How do I show this on a page?** [A website from your data](../cookbook/website.md).
- **The file is a mess.** `check --fix` sorts it and keeps your comments: [Keep files tidy](../guides/tidy.md).
- **YAML was the wrong choice.** `fiche convert` changes the format: [Change format or layout](../guides/convert.md).
- **What changed last month?** `fiche commit` writes messages that say it: [Commit messages](../guides/commits.md).
- **How do I stop mistakes from getting in?** [Git hooks and CI](../guides/ci.md).
- **Is some of the data in another repository, or at a web address?** Read it from there: [Data from somewhere else](../guides/sources.md).
- **What else is there?** [Features](features.md) has an overview, and [the demo](demo.md) shows it in one project.
