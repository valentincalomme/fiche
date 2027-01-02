# Git hooks and CI

`fiche check` prints every problem and exits with 1 if there are any. That is all a hook or a CI job needs.

## Before every commit

With [prek](https://prek.j178.dev) or [pre-commit](https://pre-commit.com), in a project that has `fiche` installed:

``` yaml
repos:
  - repo: local
    hooks:
      - id: fiche
        name: Check data files
        entry: uv run fiche check
        language: system
        pass_filenames: false
        always_run: true
```

Use `fiche check --fix` as the entry to sort files and add IDs as well. The commit then stops, so that you can look at the changes and add them.

`always_run` matters, because a change to a model can make unchanged files invalid.

A project that doesn't install `fiche` can use the hooks from its repository. They run in an environment of their own, so list the packages that your models import:

``` yaml
repos:
  - repo: https://github.com/valentincalomme/fiche
    rev: v0.3.1
    hooks:
      - id: fiche-check  # or fiche-fix
        additional_dependencies: [email-validator]
```

## On GitHub

``` yaml
- uses: actions/checkout@v7
- uses: astral-sh/setup-uv@v7
- run: uv run fiche check --format github
```

`--format github` shows each problem on its file in the pull request.

Without `fiche` in your project, use the action:

``` yaml
- uses: actions/checkout@v7
- uses: valentincalomme/fiche@v0.3.1
```

| Input | Default | Meaning |
| --- | --- | --- |
| `store` | From `pyproject.toml` | Python file with your collections |
| `working-directory` | `.` | Folder to run in |
| `python-version` | `3.14` | Python to use |
| `requirements` | None | Packages that your models import, separated by spaces |

Data [from somewhere else](sources.md) is checked too. If that is in a private repository, [the job needs a token](other-repositories.md#private-repositories). A file behind a login needs [its secret](private-sources.md#in-ci).

A hook can be skipped with `git commit --no-verify`. A check on GitHub can't, if you make it required.
