# Features

Everything starts from one model. Here is what fiche does with it, with a link to the guide for each. The examples use [the demo](demo.md).

## Find mistakes before your readers do

`fiche check` reads every file and lists everything that is wrong. Here, someone changes a skill that a project uses:

``` console
$ sed -i.bak 's/id: python/id: pyton/' data/skills.yaml && rm data/skills.yaml.bak
$ fiche check
data/projects/personal.yaml: record 1 (line 1): skills.0: 'python' is not in skills, did you mean 'pyton'?
data/projects/personal.yaml: record 2 (line 7): skills.0: 'python' is not in skills, did you mean 'pyton'?
data/skills.yaml: record 1 (line 1): id: 'pyton' is not used by any record
3 problems found
```

``` console
$ git checkout -q data
$ fiche check
5 collections, 10 records, no problems
```

- [Types, formats and required fields](../guides/collections.md), with all that Pydantic can check
- [IDs](../guides/ids.md) that are unique, and can be made from a name or the content
- [Links between records](../guides/links.md), and records that have to be used
- [Headings in Markdown files](../guides/markdown.md)
- The same check [before a commit and on GitHub](../guides/ci.md)

## Help while you write

- [Suggestions and errors in VS Code](../guides/editor.md), made from your model
- [A page in your browser](../guides/edit.md) with a form for each record
- [Questions in the terminal](../guides/add.md) for a new record, field by field
- [Instructions for coding agents](../guides/agents.md), so that they check their own edits

## Change data safely

Commands that change records take the links along, keep your comments, and can show first what they would do:

``` console
$ fiche rename skills python python-3 --dry-run | sed -n 1,2p
projects recipe-site: skills.0 -> python-3
projects photo-sorter: skills.0 -> python-3
```

- [Change or delete a record](../guides/rename-delete.md), with every link to it
- [Sort records and fill in IDs](../guides/tidy.md)
- [Import a spreadsheet](../guides/add.md#many-records-from-another-file)
- [Switch format or layout](../guides/convert.md), such as from one CSV file to a YAML file for each record

## Use it anywhere

In Python, a record is an instance of your model:

``` pycon
>>> from cv import store
>>> [project.name for project in store.load()["projects"]]
['Recipe site', 'Photo sorter']
```

For everything else, there is JSON or a database:

``` console
$ fiche export build
build/skills.json: 2 records
build/projects.json: 2 records
build/certifications.json: 2 records
build/links.json: 3 records
build/notes.json: 1 record
$ fiche sqlite build/cv.db
build/cv.db: skills (2), projects (2), certifications (2), links (3), notes (1)
```

- [Lists, lookups and filters in Python](../guides/python.md)
- [Pages of a website](../cookbook/website.md)
- [Questions in SQL](../cookbook/sql.md), and [a database for your tests](../cookbook/test-database.md)

## Know what changed

- [Commit messages](../guides/commits.md) that name the records, and say how they changed
- [The history of one record](../guides/history.md), read from Git

## When your project grows

- [Prod and dev data](../guides/stores.md) with the same model
- [Data from another repository or a website](../guides/sources.md), without copying it
- [Encrypted files](../cookbook/private-data.md), for records that not everyone may read
- [A file format of your own](../guides/custom-formats.md)

Not sure whether all this suits your case? [What it is not](../about/scope.md) says where fiche stops.
