# fiche

**Structured data in plain files, checked.** Describe a record as a Pydantic model, say which files hold them, and get typed, validated records back. The files stay ordinary YAML, TOML, JSON, CSV or Markdown that you edit by hand and keep in Git.

```python
class Skill(Record, name="skills", files="data/skills.csv"):
    id: Annotated[str, Key()]
    name: str


class Project(Record, name="projects", files="data/projects/*.yaml"):
    id: Annotated[str, Key(slug("name"))]
    name: str
    status: Literal["planned", "active", "finished"]
    skills: Annotated[list[str], Ref(Skill, on_delete="clear")] = []


store = Store(Skill, Project)
```

```text
$ fiche check
data/projects/personal.yaml: record 1: status: Input should be 'planned', 'active' or 'finished'
data/projects/personal.yaml: record 2: skills.0: 'pyhton' is not in skills, did you mean 'python'?
```

Status: early and not on PyPI. Python 3.11+, with Pydantic and PyYAML as the only dependencies.

## The pieces

| Piece | What it does |
| --- | --- |
| `Record` | A Pydantic model that also says which files hold its records |
| `Collection` | Does that for a plain `BaseModel`, or for a model with several sets of files |
| `Store` | Loads your records and checks them together |
| `Records` | A typed list with `get`, `where`, `source` and `export` |
| `Key`, `Unique` | Mark the field that is the ID, and fields that can't repeat |
| `Ref` | Links between collections. Broken ones are reported, and `on_delete` says what a deletion does. |
| `slug`, `content_hash`, `uuid` | Make an ID when you leave it out |
| `Headings` | Requires headings in a Markdown text |
| `fiche check` | Lists every problem. `--fix` sorts, adds IDs and writes defaults, and keeps your comments. |
| `fiche add`, `import`, `rename`, `delete`, `prune` | Edit records and keep their links right |
| `fiche convert` | Another format, or one file into many |
| `fiche export`, `sqlite` | JSON for a site build, or a database for SQL |
| `fiche describe`, `commit` | Commit messages that say which records changed |
| `fiche vscode` | Suggestions and errors while you type |
| `fiche skill`, the hooks and the action | The same checks for agents, commits and pull requests |

## Docs, tested

Start with the [quick start](docs/quickstart.md) or the [tutorial](docs/tutorial.md). `docs/` is a site built with [Zensical](https://zensical.org), and `just serve-docs` shows it at `localhost:8000`. It has guides for each feature, a [cookbook](docs/cookbook/index.md), and reference pages for the [commands](docs/commands.md), [Python](docs/python-reference.md) and [file formats](docs/formats.md).

The files that it shows are in `tests/usage`. The test suite runs every example and compares the output. On GitHub, those files appear as includes, so read the site for the full text.

## The demo

[`example/`](example) is a small CV website, built from data files. [The demo](docs/demo.md) explains it.

```sh
cd example
uv run python -m zensical serve
```

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md).
