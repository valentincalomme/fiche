# The demo

The repository's `example/` folder holds a small CV website. It uses fiche the way a real project would, and the other pages use its data. CI checks the data and builds the site on every push.

``` console
$ ls -p data pages
data:
certifications.csv
links/
notes/
projects/
skills.yaml

pages:
certifications.md
index.md
links.md
```

## The data

| Collection | Files | Shows |
| --- | --- | --- |
| `projects` | YAML, in a folder | Generated IDs, the latest first, links to skills |
| `certifications` | One CSV file | Dates and an optional field in a flat file |
| `skills` | One YAML file | Records that have to be used by another |
| `links` | YAML, one file per subject | No ID, but no repeated URL |
| `notes` | One Markdown file per note | Text with required headings, and an optional link to a project |

All of it is described in `cv.py`:

``` console
$ sed -n '/^class/,/^)$/p' cv.py
class Skill(BaseModel, extra="forbid"):
    id: Annotated[str, Key()]
    name: str


class Project(BaseModel, extra="forbid"):
    # Leave the ID out, and `fiche check --fix` adds it.
    id: Annotated[str, Key(slug("name"))]
    name: str
    summary: str = Field(description="One sentence, shown on the projects page.")
    status: Literal["planned", "active", "finished"]
    started: date
    skills: Annotated[list[str], Ref("skills", on_delete="clear")] = []


class Certification(BaseModel, extra="forbid"):
    id: Annotated[str, Key()]
    name: str
    issuer: str
    issued: date
    expires: date | None = None


class Link(BaseModel, extra="forbid"):
    title: str
    url: Annotated[HttpUrl, Unique()]
    category: str
    tags: list[str] = []


class Note(BaseModel, extra="forbid"):
    title: str
    published: date
    project: Annotated[str, Ref("projects")] | None = None
    content: Annotated[str, Headings("# *", "*", "## What I learned")]


PROJECTS = Collection(Project, "projects/**/*.yaml", root=DATA, sort="-started")
CERTIFICATIONS = Collection(Certification, "certifications.csv", root=DATA)
SKILLS = Collection(Skill, "skills.yaml", root=DATA, must_be_referenced=True)
LINKS = Collection(Link, "links/**/*.yaml", root=DATA, sort="title")
NOTES = Collection(Note, "notes/*.md", root=DATA, body="content")

store = Store(
    projects=PROJECTS,
    certifications=CERTIFICATIONS,
    skills=SKILLS,
    links=LINKS,
    notes=NOTES,
)
```

## Run it

In a copy of the repository:

``` sh
cd example
uv run fiche check
uv run python -m zensical build --clean
```

The site is then in `site/`. For a preview while you write pages, use `uv run python -m zensical serve`.

## The pages

`site_data.py` gives every page the records, and one function to write out skill names:

``` console
$ cat site_data.py
"""Gives every page of the site the records, by the names in the store."""

from typing import Any

from cv import store


def define_env(env: Any) -> None:
    data = store.load()
    for name, records in data.items():
        env.variables[name] = records

    @env.macro
    def skill_names(project: Any) -> str:
        return ", ".join(data["skills"].get(skill).name for skill in project.skills)
```

A page then loops over them. The table of certifications sorts them and fills in what's empty:

``` console
$ cat pages/certifications.md
# Certifications

| Name | Issuer | Issued | Expires |
| --- | --- | --- | --- |
{% for c in certifications | sort(attribute="issued", reverse=true) -%}
| {{ c.name }} | {{ c.issuer }} | {{ c.issued }} | {{ c.expires or "Never" }} |
{% endfor %}
```

``` console
$ python -m zensical build --clean > build.log
No issues found
$ grep "<td>" site/certifications/index.html
<td>Cloud Basics</td>
<td>Example Institute</td>
<td>2025-03-02</td>
<td>2028-03-02</td>
<td>Data Modelling</td>
<td>Example Academy</td>
<td>2024-11-20</td>
<td>Never</td>
```

## What it leaves out

- `import`, `convert`, `prune` and `sqlite` are for occasional use, so nothing here depends on them.
- The site doesn't show the notes. They exercise [Markdown files](guides/markdown.md) in the tests.
- A real project would also have the hook or the workflow from [Pre-commit and CI](ci.md).
