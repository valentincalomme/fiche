# Working on fiche

## Setup

You need [uv](https://docs.astral.sh/uv/), [just](https://just.systems) and, for the git hooks, [prek](https://prek.j178.dev). `mise install` gets all three. Python comes from uv.

```sh
uv sync
just        # lint, types and tests
prek install --prepare-hooks  # optional: run ruff and ty before every commit
```

## Commands

CI runs the same recipes, so a green `just ci` means a green CI run.

| Recipe | What it does |
| --- | --- |
| `just` / `just check` | ruff, ty and pytest |
| `just ci` | Everything that CI runs: also the docs site and the demo |
| `just hooks` | The git hooks, on every file |
| `just fix` | Let ruff fix what it can |
| `just test -k links` | pytest, with any arguments |
| `just sync` | Put the real output of every command into the docs |
| `just docs` / `just serve-docs` | Build or serve the docs site |
| `just demo` | Check the demo's data and build its site |

## Writing docs

`tests/docs.py` runs each page from top to bottom, in a new folder with a copy of `example/`. A page with `example: false` in its front matter starts with an empty folder.

| Block | What happens |
| --- | --- |
| ```` ``` python title="cv.py" ```` | The file is written. Keep its text in `tests/usage/PAGE/`, and include it with `--8<-- "tests/usage/..."`. This works for any language. |
| ```` ``` console ```` | The lines that start with `$` run, and the output has to match |
| ```` ``` pycon ```` | A Python session, also compared |
| ```` ``` python ```` | The code has to run without errors |
| Anything else, such as `sh`, `yaml` or `text` | Only shown |

Write the `$` lines and run `just sync` to fill in the output. Read the diff before you commit it: the script records what happens, and not what should happen.

Tests also check that every command, option and public name is documented, that links between pages work, that a page shows every file in `tests/usage`, and that each page is in the navigation.

## Publishing the docs

The `docs` workflow publishes the site to GitHub Pages, and only runs when you start it. To turn it on, choose "GitHub Actions" under Settings, Pages, Source. For a private repository, Pages needs a paid GitHub plan, and the site is normally public all the same.
