---
example: false
---

# Tutorial: a CV that becomes a website

This tutorial starts from an empty folder. You keep your projects in a file, link them to your skills, and end with a web page that can't show a mistake that a check would find. You need Python 3.11 or later and Git.

## 1. Install

Make a project, and add `fiche` to it:

``` sh
uv init cv && cd cv
uv add fiche
```

Run the commands below with `uv run` in front, or activate the environment first.

## 2. Describe your data

A class says what a record looks like, and a store knows which files hold such records:

``` python title="cv.py"
--8<-- "tests/usage/tutorial/step1/cv.py"
```

- `Store("data")` is everything in the folder `data`.
- `@store.collection` registers the class below it with a file in that folder. Its records together are a collection, which the commands call `projects`, after the file.
- `Record` is a Pydantic model for records in files. It reports fields that the model doesn't have, such as the typo `strated`.
- `Key()` makes `id` the field that identifies a project, so two projects can't have the same one.

Tell the commands where to find it:

``` toml title="pyproject.toml"
--8<-- "tests/usage/tutorial/pyproject.toml"
```

If you ran `uv init`, add those two lines to the `pyproject.toml` that it made.

## 3. Write some data

``` yaml title="data/projects.yaml"
--8<-- "tests/usage/tutorial/step1/data/projects.yaml"
```

There are two mistakes in this file. Ask `fiche` to find them:

``` console
$ fiche check
data/projects.yaml: record 1 (line 1): status: Input should be 'planned', 'active' or 'finished'
data/projects.yaml: record 2 (line 5): status: Field required
2 problems found
```

Every problem is listed at once, with its place. Correct both:

``` yaml title="data/projects.yaml"
--8<-- "tests/usage/tutorial/step2/data/projects.yaml"
```

``` console
$ fiche check
1 collection, 2 records, no problems
```

Everything is valid now. Save this state in Git:

``` console
$ git add -A && git commit -q -m "Start my CV"
```

## 4. Use it from Python

``` pycon
>>> from cv import store
>>> projects = store.load()["projects"]
>>> projects.get("photo-sorter").name
'Photo sorter'
>>> [p.name for p in projects.where(status="active")]
['Recipe site']
>>> projects.get("recipe-site").started
datetime.date(2026, 2, 1)
```

The records are instances of your own model, so dates are dates and your editor knows every field.

## 5. Link two collections

Projects use skills. Give skills a file of their own, and let projects refer to them:

``` python title="cv.py"
--8<-- "tests/usage/tutorial/step2/cv.py"
```

``` csv title="data/skills.csv"
--8<-- "tests/usage/tutorial/data/skills.csv"
```

This also adds two conveniences. `Key(slug("name"))` makes an ID for projects that have none, and `sort="-started"` puts the latest project first.

## 6. Add a record

`fiche add projects` asks for each field in turn. You can also give the fields yourself:

``` console
$ fiche add projects name="Garden log" status=planned started=2026-11-20 skills=python
added garden-log to data/projects.yaml
$ git diff data
diff --git a/data/projects.yaml b/data/projects.yaml
index 891b037..becbf5f 100644
--- a/data/projects.yaml
+++ b/data/projects.yaml
@@ -1,3 +1,8 @@
+- id: garden-log
+  name: Garden log
+  status: planned
+  started: 2026-11-20
+  skills: [python]
 - id: recipe-site
   name: Recipe site
   status: active
```

The new project got an ID and went to the right place in the file.

A mistake is refused, and nothing is written:

``` console
$ fiche add projects name="Bird log" status=planned started=2026-12-01 skills=pyhton
nothing was added:
  data/projects.yaml: record 1 (line 1): skills.0: 'pyhton' is not in skills, did you mean 'python'?
```

## 7. Commit with a message about the data

``` console
$ git add cv.py data/skills.csv
$ fiche commit -m "Winter plans"
Update skills: 1 added; projects: 1 added

Winter plans

skills:
+ python

projects:
+ garden-log
```

`fiche commit` commits the data files and nothing else. The message lists the records that changed.

## 8. Get help while you type

``` console
$ fiche vscode
skills: skipped, only JSON, YAML and TOML files get editor support
projects: data/projects.yaml
```

VS Code now suggests field names and the three values of `status`, and underlines a value that doesn't fit. YAML needs the Red Hat extension. The CSV file was skipped, because editors don't support schemas for CSV. [Suggestions in VS Code](../guides/editor.md) has the details.

## 9. Put it on a page

[Zensical](https://zensical.org) builds a website from Markdown files. Its pages can use your records directly. Install it with `uv add zensical`, and add two files and a page:

``` toml title="zensical.toml"
--8<-- "tests/usage/tutorial/zensical.toml"
```

``` python title="site_data.py"
--8<-- "tests/usage/tutorial/site_data.py"
```

``` markdown title="docs/index.md"
--8<-- "tests/usage/tutorial/docs/index.md"
```

``` console
$ python -m zensical build --clean > build.log
No issues found
$ grep "<strong>" site/index.html
<p><strong>Garden log</strong>, since 2026</p>
<p><strong>Recipe site</strong>, since 2026</p>
<p><strong>Photo sorter</strong>, since 2024</p>
```

The projects are in the order of the file, so the latest comes first. Another site generator can read JSON instead: see [A website from your data](../cookbook/website.md).

## 10. Make it impossible to publish a mistake

Break something, and build again:

``` console
$ perl -pi -e 's/finished/done/' data/projects.yaml
$ python -m zensical build --clean > build.log 2>&1 || echo "The build failed"
The build failed
$ grep "record 3" build.log
  data/projects.yaml: record 3 (line 10): status: Input should be 'planned', 'active' or 'finished'
$ fiche check
data/projects.yaml: record 3 (line 10): status: Input should be 'planned', 'active' or 'finished'
1 problem found
$ git checkout -q data/projects.yaml
```

The build stops, so the old site stays online. To find the mistake even earlier, run `fiche check` before every commit and on every pull request. [Git hooks and CI](../guides/ci.md) shows how.

## Where next

- [Designing your data](../guides/design.md) collects the rules of thumb behind the choices above.
- The [cookbook](../cookbook/index.md) covers situations that come up in most projects, such as a reading list, long texts, or a model that changes.
- [The demo](demo.md) is a finished version of this site, with certifications, links and notes.
