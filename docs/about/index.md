---
example: false
---

# Why fiche

fiche began with a website. Its author builds static sites, and kept finding the same kind of data in them: projects, certifications, useful links, the parts of a CV. None of it needs a database. It changes slowly, people edit it by hand, and Git keeps its history.

So it goes in a YAML or CSV file. That works, until it doesn't:

- **Nothing checks it.** A misspelled field, a missing date or a link to a skill that isn't there shows up as a broken page, or not at all.
- **Nothing says what belongs in it.** The rules are in your head, or spread over the templates that use the data.
- **It gets copied.** The website wants a page, a script wants JSON, a test wants a database. Each copy goes out of date on its own.
- **Git shows lines, and not records.** "Changed 14 lines in projects.yaml" doesn't say that one project was finished.

Code has answers to all of these: types, checks before a merge, one definition, and a history that you can read. fiche gives them to data in files.

## What it is

fiche is a Python package with a command line. You describe a record once, as a [Pydantic](https://docs.pydantic.dev) model, and say which files hold such records. From that one description, fiche can:

- load the files as typed Python objects
- check every record, and the links between them
- help while you type, in your editor or on a page in your browser
- sort, rename, delete, import and convert records, without losing your comments
- write JSON for a website, or a SQLite database for queries and tests
- describe in a commit message which records changed, and read their history from Git

[Features](../start/features.md) shows each of them. They are optional: a model, a file and `fiche check` are already useful.

## Who it's for

- **You have a website with lists on it,** and want to keep the data apart from the pages. This is where fiche comes from.
- **You need realistic data in your tests.** Readable files fill [a small database](../cookbook/test-database.md), and a new case is a few lines in a file.
- **You share data between projects,** such as tags or prices, and want [one place](../guides/other-repositories.md) where it's written and checked.
- **You let a coding agent edit your data,** and want [a check that doesn't depend on its judgment](../guides/agents.md).

If yours isn't there, [what it is not](scope.md) and [how it compares](compare.md) help you decide.

## What it stands for

- **The file is enough.** You can read and change everything in a text editor. If you stop using fiche, you still have your data.
- **The model is the only description.** There is no second schema to keep up to date.
- **What you wrote stays yours.** fiche doesn't change a value unless you ask for it.

[How it works, and why](how-it-works.md) has the choices that follow from this.

## The name

*Fiche* is the French and Dutch word for an index card: one card, one record, in a drawer that you can go through by hand.
