# fiche

<img src="https://valentincalomme.github.io/fiche/assets/logo.png" alt="Logo of fiche: a database with drawers full of data files" width="180">

[![Version](https://img.shields.io/pypi/v/fiche?label=version)](https://pypi.org/project/fiche/#history)
[![Python versions](https://img.shields.io/python/required-version-toml?tomlFilePath=https%3A%2F%2Fraw.githubusercontent.com%2Fvalentincalomme%2Ffiche%2Fmain%2Fpyproject.toml)](https://github.com/valentincalomme/fiche/blob/main/pyproject.toml)
[![Status](https://img.shields.io/pypi/status/fiche)](https://pypi.org/project/fiche/)
[![Downloads per month](https://img.shields.io/pypi/dm/fiche)](https://pypistats.org/packages/fiche)
[![Used by](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fpackages.ecosyste.ms%2Fapi%2Fv1%2Fregistries%2Fpypi.org%2Fpackages%2Ffiche&query=%24.dependent_repos_count&suffix=%20repositories&label=used%20by&color=blue)](https://github.com/valentincalomme/fiche/network/dependents)
[![License: MIT](https://img.shields.io/github/license/valentincalomme/fiche)](https://github.com/valentincalomme/fiche/blob/main/LICENSE)
[![Slimify](https://img.shields.io/endpoint?url=https%3A%2F%2Fvalentincalomme.github.io%2Ffiche%2Fbadge.json)](https://github.com/valentincalomme/slimify)

[![CI](https://github.com/valentincalomme/fiche/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/valentincalomme/fiche/actions/workflows/ci.yml)
[![Test coverage](https://img.shields.io/badge/dynamic/toml?url=https%3A%2F%2Fraw.githubusercontent.com%2Fvalentincalomme%2Ffiche%2Fmain%2F.config%2Fcoverage.toml&query=%24.report.fail_under&suffix=%25&label=coverage&color=brightgreen)](https://valentincalomme.github.io/fiche/dev/contributing/#write-tests)
[![ty](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Fastral-sh%2Fty%2Fmain%2Fassets%2Fbadge%2Fv0.json)](https://github.com/astral-sh/ty)
[![Ruff](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Fastral-sh%2Fruff%2Fmain%2Fassets%2Fbadge%2Fv2.json)](https://github.com/astral-sh/ruff)
[![uv](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Fastral-sh%2Fuv%2Fmain%2Fassets%2Fbadge%2Fv0.json)](https://github.com/astral-sh/uv)

**Structured data in plain files, checked.**

Some data belongs in your repository: the projects on your website, a list of links, certifications, prices. It changes slowly, people edit it by hand, and Git keeps its history. But nothing checks it, until a typo breaks a page.

fiche does. Describe a record as a [Pydantic](https://docs.pydantic.dev) model, say which files hold them, and get typed, validated records back. The files stay ordinary YAML, TOML, JSON, CSV, text or Markdown.

![A terminal, where fiche check finds a URL without https in links.yaml. After the correction there are no problems, and fiche export writes the records as JSON.](https://valentincalomme.github.io/fiche/assets/recordings/check.gif)

## Install

You need Python 3.11 or later. Pydantic and PyYAML are the only dependencies.

```bash
uv add fiche
```

## Quick start

Describe a record, in `data.py`:

```python
from typing import Annotated

from pydantic import HttpUrl

from fiche import Record, Store, Unique

store = Store()


@store.collection("links.yaml")
class Link(Record):
    title: str
    url: Annotated[HttpUrl, Unique()]
    tags: list[str] = []
```

Write some, in `links.yaml`:

```yaml
- title: Zensical
  url: https://zensical.org
  tags: [static-site]
- title: Pydantic
  url: docs.pydantic.dev
```

Tell fiche where the model is, in `pyproject.toml`:

```toml
[tool.fiche]
store = "data.py"
```

And check them:

```console
$ fiche check
links.yaml: record 2 (line 4): url: Input should be a valid URL, relative URL without a base
1 problem found
```

Your own code gets instances of the model, with `store.load()["links"]`. Anything else can read the JSON that `fiche export` writes. The [quick start](https://valentincalomme.github.io/fiche/start/) goes on from here.

## Features

- **[Links between records](https://valentincalomme.github.io/fiche/guides/links/).** A project that refers to a skill that doesn't exist is an error, with a suggestion for the one you probably meant.
- **[IDs](https://valentincalomme.github.io/fiche/guides/ids/)** that you write, or that are made from a name, the content or at random. No two records can have the same one.
- **[Tidy files](https://valentincalomme.github.io/fiche/guides/tidy/).** `fiche check --fix` sorts records, adds IDs and writes defaults, and keeps your comments.
- **[Safe changes](https://valentincalomme.github.io/fiche/guides/rename-delete/).** `fiche rename` and `delete` take every link to a record along. `add` asks for the fields one by one, and `import` reads another file.
- **[Another format or layout](https://valentincalomme.github.io/fiche/guides/convert/)**, such as from one CSV file to a YAML file for each record.
- **[Commit messages](https://valentincalomme.github.io/fiche/guides/commits/)** that say which records changed, and how.
- **[The history of a record](https://valentincalomme.github.io/fiche/guides/history/)**, read from Git and compared by record instead of by line.
- **[Suggestions in VS Code](https://valentincalomme.github.io/fiche/guides/editor/)** while you type, made from your model.
- **[Git hooks and a GitHub Action](https://valentincalomme.github.io/fiche/guides/ci/)** that run the same checks, and [instructions](https://valentincalomme.github.io/fiche/guides/agents/) that make coding agents check their own edits.
- **[JSON](https://valentincalomme.github.io/fiche/cookbook/website/) and [SQLite](https://valentincalomme.github.io/fiche/cookbook/sql/)**, made from your files for a website or for questions in SQL.

## What to expect

- fiche is young. Until version 1.0, a new middle number, such as 0.2.0, can change how something works.
- It is for data that people edit, with up to some thousands of records. Every command reads every file.
- For a single small list, or data that programs write all day, [something else fits better](https://valentincalomme.github.io/fiche/about/compare/).

## Documentation

- [About](https://valentincalomme.github.io/fiche/about/): why fiche exists, [what it is not](https://valentincalomme.github.io/fiche/about/scope/), and [how it compares](https://valentincalomme.github.io/fiche/about/compare/) to other tools.
- [Get started](https://valentincalomme.github.io/fiche/start/) with the quick start, or a [tutorial](https://valentincalomme.github.io/fiche/start/tutorial/) that ends with a website.
- [Guides](https://valentincalomme.github.io/fiche/guides/) for each feature, and a [cookbook](https://valentincalomme.github.io/fiche/cookbook/) for whole problems.
- Reference for every [command](https://valentincalomme.github.io/fiche/reference/commands/), for [Python](https://valentincalomme.github.io/fiche/reference/python/) and for the [file formats](https://valentincalomme.github.io/fiche/reference/formats/).

Every example in it is run by the tests. It describes the last release. What is new on `main` is in the [documentation of the version in development](https://valentincalomme.github.io/fiche/dev/).

## Contributing

The [documentation for contributors](https://valentincalomme.github.io/fiche/dev/contributing/) has the setup, the rules and the reasons behind them.

## License

[MIT](https://github.com/valentincalomme/fiche/blob/main/LICENSE)
