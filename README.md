# fiche

Define a Pydantic model and say where its files live. Get back typed, validated records.

```python
from pydantic import BaseModel, HttpUrl
from fiche import Collection


class Link(BaseModel, extra="forbid"):
    id: str
    title: str
    url: HttpUrl
    category: str


LINKS = Collection(Link, "data/links/**/*.yaml", key="id")

links = LINKS.load()  # typed records, or one error listing every problem
links.get("zensical")  # look up by key
links.where(category="python")  # filter by field
links.where(lambda l: "py" in l.title)  # or by any condition

links.export("site/data/links.json")  # or .jsonl

LINKS.check()  # the list of problems, without raising
```

## Several collections, linked together

Group collections in a `Store` to let their records refer to each other.

```python
from typing import Annotated
from fiche import Collection, Ref, Store


class Project(BaseModel):
    id: str
    skills: Annotated[list[str], Ref("skills")] = []


PROJECTS = Collection(Project, "data/projects/*.yaml", key="id")
SKILLS = Collection(Skill, "data/skills.yaml", key="id", must_be_referenced=True)
store = Store(projects=PROJECTS, skills=SKILLS)

data = store.load()  # checks everything, links included
data[PROJECTS].get("cv-site")  # typed; data["projects"] works too
```

- `Ref("skills")` means each value must be the key of an existing skill. It also works inside nested models.
- `must_be_referenced=True` reports records that no other record refers to.

## IDs and duplicates

| You want | Settings |
| --- | --- |
| An ID you write yourself | `key="id"` |
| No ID, duplicates allowed | nothing |
| No ID, no repeated URL | `unique="url"` |
| No ID, no repeated combination | `unique=["folder", "title"]` |
| No ID, no identical records | `unique=True` |

As in SQL, records where a `unique` field is None are never duplicates.

A missing ID can be generated. `check` reports it, and `check --fix` writes it into the file, where it then stays.

| Setting | ID |
| --- | --- |
| `generate=slug("name")` | `recipe-site`, then `recipe-site-2` if that is taken |
| `generate=content_hash("url")` | The same ID for the same URL, so a repeated URL is a duplicate |
| `generate=uuid()` | Random |

## SQLite

`fiche sqlite build/data.db` writes every collection to a database, to query with SQL. From Python, use `store.load().to_sqlite("build/data.db")`.

- Each collection becomes a table. `key`, `unique` and `Ref` become a primary key, unique constraint and foreign key.
- Lists and nested data are stored as JSON text. A list of references also gets its own table: `projects_skills` has the columns `record`, `position` and `target`.
- `unique=True` has no constraint, because SQLite treats empty values differently.

The files stay the source. The database is rebuilt each time, so changes made in it are lost, and it belongs in `.gitignore`. A database that this command didn't make is never replaced.

## Keeping files tidy

- `sort=["folder", "-added"]` orders the records in each file. A minus sign puts the highest first.
- `populate_defaults=True` writes default values out, so changing a default doesn't alter old records.
- A default that may differ on each load, such as today's date, always has to be written out.

`check` reports what is untidy, but `load()` still accepts it. `check --fix` corrects it. It never deletes a record or changes a value you wrote.

Comments stay with their record: a comment directly above a record moves with it. Leave a blank line under a comment that is about the whole file.

Every change is reloaded and compared before it is written. If a file can't be changed safely, nothing is written.

## Markdown

A Markdown file is one record, made of its front matter. Set `body="content"` to get the text below it in a field.

## Where a record came from

`links.source(record)` gives the file and position. `export --with-source` adds them as `_source`.

### Required headings

```python
content: Annotated[str, Headings("# *", "*", "## What I learned")]
```

The text must have these headings, in this order. `"## *"` stands for one heading of that level with any text, and `"*"` for any number of other headings. For rules about what a section contains, use a tool such as [mdschema](https://github.com/jackchuka/mdschema).

## Adding records

`fiche add projects` asks for each field, lists the choices, and checks every answer. It shows the record before writing it. For scripts, give the fields instead:

```
fiche add projects name="Garden log" status=active skills=python,git --no-input
```

`fiche import links bookmarks.csv` adds the records of another file, in any supported format.

- `--map Address=url` renames a field, and `--map Notes=` leaves it out.
- `--at items` reads the records under a top-level entry.
- `--on-duplicate skip` skips records you already have. By default, a duplicate stops the import. Duplicates are found by `key` and `unique`. IDs made with `slug()` never collide, so set `unique` too if you import the same file twice.

Both write to the collection's only file. If there are several, pass `--file`, or set `new_records="links/inbox.yaml"` on the collection. `new_records="projects/{id}.yaml"` gives each record its own file.

Nothing is written unless every new record is valid, including its links. A new record of a `must_be_referenced` collection is accepted, and `check` reports it until something refers to it.

## Changing an ID and deleting records

`fiche rename projects old-site new-site` changes the ID and every link to it. If the file is named after the record, it is renamed too. IDs mentioned inside texts stay as they are.

`fiche delete projects old-site` also deals with the records that refer to it. Say how on the link:

```python
project: Annotated[str, Ref("projects", on_delete="cascade")]
```

| `on_delete` | What happens to a record that refers to a deleted one |
| --- | --- |
| `"restrict"` (default) | Nothing is deleted while it exists |
| `"cascade"` | It is deleted too, even if only one item of its list refers to the deleted record |
| `"clear"` | The field is removed, so it gets its default. In a list, only that item is removed. |

If records were removed by hand, `fiche prune` does the same for the links that broke. It also deletes unused records of `must_be_referenced` collections.

These commands list every record they affect and ask first. `--yes` skips the question and `--dry-run` only shows the changes. A comment directly above a deleted record goes with it.

`describe` reports a new ID as a rename if nothing else in the record changed, so commit a rename before making other edits.

## Changing format or layout

```
fiche convert links --to toml                      # same files, other format
fiche convert projects --into 'projects/{id}.yaml'  # a file for each record
fiche convert projects --into projects.yaml         # one file for all
```

Paths are relative to the collection's `root`. The new files are read back and compared with the old ones before anything is written, and the old files are then removed. Afterwards, the command tells you the new pattern to put in your Python file.

It refuses if something would be lost, such as nested data in CSV. Comments can't be carried over, so files that have them need `--drop-comments`.

## Supported formats

All of them are plain text that Git shows line by line.

| Format | Files | Records | `check --fix` |
| --- | --- | --- | --- |
| YAML | `.yaml`, `.yml` | A list gives one per item. A mapping is a single record. | Yes, keeps comments |
| TOML | `.toml` | Same as YAML | Yes, keeps comments |
| JSON | `.json` | Same as YAML | Yes |
| JSON with comments | `.jsonc` | Same as YAML | Only files without comments or trailing commas |
| JSON Lines | `.jsonl` | One per line | Yes |
| CSV, TSV | `.csv`, `.tsv` | One per row. Empty cells count as missing. | Yes |
| Markdown | `.md`, `.markdown` | One per file, from its YAML front matter | Yes, never touches the text below |

If the records sit under a top-level entry, as they must for a TOML list, pass `at="links"`.

## What counts as a problem

- A record that doesn't fit the model
- A `key` or `unique` value used twice, even in different files
- A link to a record that doesn't exist, or an unused record that must be referenced
- A file that can't be parsed, or has an unsupported extension
- A pattern that matches no files

Pydantic ignores unknown fields by default. Use `extra="forbid"`, as above, to catch typos in field names.

Patterns are relative to the current directory unless you pass `root=`.

## Commands

Tell the commands where your collections are defined, in `pyproject.toml`:

```toml
[tool.fiche]
store = "cv.py"
```

or pass `--store cv.py`.

```
fiche check                 # validate everything, exit 1 on problems
fiche check --fix           # sort, add missing IDs, write defaults (--dry-run to preview)
fiche sort links            # only sort, all collections or some
fiche populate links        # write out every default
fiche add projects          # add a record, asking for its fields
fiche import links new.csv  # add the records of another file
fiche convert links --to toml  # change the format or layout of the files
fiche rename projects old new  # change an ID, and every link to it
fiche delete projects old   # delete a record, and what depends on it
fiche prune                 # clean up after records removed by hand
fiche export site/data      # write projects.json, links.json, ... (--format jsonl)
fiche sqlite build/data.db  # write a SQLite database (--with-source to add files)
fiche vscode                # autocomplete and linting, run from the workspace root
fiche skill                 # write instructions for AI agents
fiche describe              # print a commit message (--since main to compare a branch)
fiche commit -m "Why"       # commit only the data files, with that message
```

`export` and `commit` refuse invalid data.

## AI agents

`fiche skill` writes an [Agent Skill](https://agentskills.io) to `.agents/skills` and `.claude/skills`. It tells an agent where your data and models are, and to run `check --fix` after every edit until it passes. Run it again after changing your collections.

An agent can ignore a skill. A hook or a CI check can't be ignored as easily, so use one of those too.

## Checking every commit

With [pre-commit](https://pre-commit.com), in `.pre-commit-config.yaml`:

```yaml
repos:
  - repo: local
    hooks:
      - id: fiche
        name: Check data files
        entry: uv run fiche check   # or check --fix
        language: system
        pass_filenames: false
        always_run: true
```

Projects that don't install this package can use `fiche-check` or `fiche-fix` from its repository instead. Those run in their own environment, so packages that your models import go in `additional_dependencies`.

In GitHub Actions, if your project already installs this package:

```yaml
- run: uv run fiche check --format github
```

`--format github` shows each problem on its file in the pull request. `action.yml` does the same for projects that don't install the package.

## VS Code

`vscode` writes a JSON Schema per collection to `.vscode/schemas` and links it to your pattern.
Run it again after changing a model.

| Format | Needs |
| --- | --- |
| JSON, JSONC | Nothing, VS Code supports it |
| YAML | The Red Hat YAML extension |
| TOML | The Tombi extension (configured through `tombi.toml`) |
| CSV, TSV, JSONL, Markdown | Not supported |

The editor can't see rules written in Python (validators), duplicates or broken links. `check` covers them.

## Dependencies

Only Pydantic and PyYAML. The only compiled code they need is Pydantic's own core. Everything else here uses Python's standard library.

## Try it

```
uv run example/cv.py
uv run fiche check
uv run fiche export site/data
uv run pytest
```
