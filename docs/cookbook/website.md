# A website from your data

The same list should appear on a page and stay usable elsewhere, and a mistake in it shouldn't reach the site. There are two ways: let the site read exported JSON, or let it load the records in Python.

## Export JSON

``` console
$ fiche export build/data
build/data/skills.json: 2 records
build/data/projects.json: 2 records
build/data/certifications.json: 2 records
build/data/links.json: 3 records
build/data/notes.json: 1 record
$ head -n 8 build/data/projects.json
[
  {
    "id": "recipe-site",
    "name": "Recipe site",
    "summary": "Static site for family recipes, built with Zensical.",
    "status": "active",
    "started": "2026-02-01",
    "skills": [
```

Each collection becomes one file. Run this before your site's build, and stop if it fails:

``` sh
fiche export build/data && npm run build
```

Everything is checked first. If one record is invalid, no file is written and the command fails, so the old site stays online.

- `--format jsonl` writes one record per line.
- `--with-source` adds the file and position of each record, for example for an "edit this page" link.
- Defaults are filled in, so your templates can rely on every field.
- Fields have the name that they have in the class, also if the files use an [alias](../guides/collections.md#stricter-or-looser-models).
- A Pydantic `computed_field` is included, which saves a calculation in each template.

From Python, `records.export("path.json")` writes any selection:

``` pycon
>>> from cv import store
>>> active = store.load()["projects"].where(status="active")
>>> active.export("build/active.json")
```

## Zensical

[Zensical](https://zensical.org) runs on Python, so its pages can use your records directly, through its macros extension. This was tested with Zensical 0.1.8.

Turn the extension on:

``` toml title="zensical.toml"
--8<-- "tests/usage/cookbook/website/zensical.toml"
```

Pass every collection to the pages:

``` python title="site_data.py"
--8<-- "tests/usage/cookbook/website/site_data.py"
```

Use them in a page:

``` markdown title="docs/index.md"
--8<-- "tests/usage/cookbook/website/docs/index.md"
```

Build with `python -m`, which lets Python find `cv.py`, and with `--clean`:

``` console
$ python -m zensical build --clean > build.log
No issues found
$ grep "Recipe site" site/index.html
<li><strong>Recipe site</strong>: Static site for family recipes, built with Zensical. (since 2026)</li>
```

An invalid record stops the build with the list of problems. [The demo](../start/demo.md) has more pages like this one, with a table and grouped links.

## Build it in GitHub Actions

Check the data in the same job, before the build:

``` yaml
steps:
  - uses: actions/checkout@v7
  - uses: astral-sh/setup-uv@v7
  - run: uv run fiche check --format github
  - run: uv run python -m zensical build --clean
```

## Pitfalls

- **Building Zensical without `--clean`.** It doesn't notice changes in your data files, so it can show old data.
- **Running `zensical` instead of `python -m zensical`.** The page then fails with `No module named 'cv'`.
- **Committing exported files.** They can disagree with your data. Make them during the build, and add them to `.gitignore`.
- **Renaming a collection.** The old JSON file stays in the folder. Empty the folder before an export if your site reads everything in it.
