---
example: false
---

<div class="hero" markdown>

![Logo of fiche: a database with drawers full of data files](assets/logo.png)

# fiche

**Structured data in plain files, checked.**

[Get started](start/index.md){ .md-button .md-button--primary }
[See the demo](start/demo.md){ .md-button }

</div>

fiche turns a folder of data files into typed records. You describe a record as a [Pydantic](https://docs.pydantic.dev) model and say which files hold them. fiche then loads the files, finds mistakes, keeps the files tidy, and hands the records to your website or anything else that needs them. The files stay ordinary YAML, TOML, JSON, CSV, text or Markdown that you edit by hand and keep in Git.

<img src="assets/recordings/check.gif" alt="A terminal, where fiche check finds a URL without https in links.yaml. After the correction there are no problems, and fiche export writes the records as JSON.">

The idea behind it is that a list of projects, certifications or links deserves the same care as code: a definition in one place, checks before it's published, and a history that says what changed.

## Where to start

- **New here?** The [quick start](start/index.md) is a model, a file and one command. The [tutorial](start/tutorial.md) goes on from there, to a CV on a website.
- **Deciding whether it fits?** [The demo](start/demo.md) shows all of it in one project, and [when to use something else](start/compare.md) names the alternatives.
- **Something to do?** There is a guide for each feature, from [designing your data](guides/design.md) to [git hooks and CI](guides/ci.md). The [cookbook](cookbook/index.md) solves whole problems, such as a reading list or a model that changes.
- **A message you don't understand?** See [problems and solutions](guides/problems.md).
- **Looking something up?** The reference has every [command](reference/commands.md), everything in [Python](reference/python.md), and the [file formats](reference/formats.md).
- **Want to help?** [Contributing](contributing/index.md) has the setup and the rules.

## Every example runs

Every file in these docs is kept in `tests/usage`, and included when the site is built. The test suite follows each page from top to bottom: it puts the files in a new folder, runs the commands and compares what they print. An example that stops working fails a test. Code that needs an outside service, such as a GitHub workflow, is the exception.

Most pages use the project from [the demo](start/demo.md).
