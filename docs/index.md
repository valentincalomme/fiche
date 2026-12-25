---
example: false
---

# fiche

**Structured data in plain files, checked.**

fiche turns a folder of data files into typed records. You describe a record as a [Pydantic](https://docs.pydantic.dev) model and say which files hold them. fiche then loads the files, finds mistakes, keeps the files tidy, and hands the records to your website or anything else that needs them. The files stay ordinary YAML, TOML, JSON, CSV or Markdown that you edit by hand and keep in Git.

The idea behind it is that a list of projects, certifications or links deserves the same care as code: a definition in one place, checks before it's published, and a history that says what changed.

## Where to start

- [Quick start](quickstart.md): a model, a file and one command. All you need to begin.
- [Tutorial](tutorial.md): a CV that grows from one file to a website. Models, checks, links, IDs, commits and pages.
- [Designing your data](design.md): how to choose fields, IDs, links, formats and files.
- Guides, one for each feature: [models and files](guides/collections.md), [IDs](guides/ids.md), [links](guides/links.md), [Markdown](guides/markdown.md), [tidy files](guides/tidy.md), [adding and importing](guides/add.md), [renaming and deleting](guides/rename-delete.md), [converting](guides/convert.md), [commit messages](guides/commits.md), [Python](guides/python.md), [VS Code](guides/editor.md) and [plain Pydantic models](guides/plain-models.md).
- [Cookbook](cookbook/index.md): a website, a reading list, long texts, a spreadsheet, a changing model, SQL and tests.
- [The demo](demo.md): a small CV website, built from data files.
- [Commands](commands.md), [Python reference](python-reference.md), [file formats](formats.md), and [problems and solutions](problems.md).
- [Pre-commit and CI](ci.md): the git hooks and the GitHub Action that run the checks.
- [Coding agents](agents.md): a skill that makes an agent check its own edits.
- [How it works, and why](how-it-works.md), and [when to use something else](compare.md).

## Every example runs

Every file in these docs is kept in `tests/usage`, and included when the site is built. The test suite follows each page from top to bottom: it puts the files in a new folder, runs the commands and compares what they print. An example that stops working fails a test. Code that needs an outside service, such as a GitHub workflow, is the exception.

Most pages use the project from [the demo](demo.md).
