---
example: false
---

# How it compares

fiche suits several lists that you edit by hand, keep in Git and use in more than one place. In other situations, another tool is the better choice:

| Your situation | Better choice |
| --- | --- |
| One small list | Pydantic and a few lines of Python |
| Only YAML, and you mainly want help in your editor | [Pydantic YAML Validator](https://github.com/tangkong/pydantic-yaml-validator) |
| You already have a JSON Schema and only want a check | [check-jsonschema](https://check-jsonschema.readthedocs.io) |
| A site built with Astro | [Astro's content collections](https://docs.astro.build/en/guides/content-collections/) |
| Editors who don't use Git, and need a page online | A CMS that saves to Git, such as [Decap CMS](https://decapcms.org) |
| Large tables from many sources, such as Excel and SQL | [Frictionless](https://framework.frictionlessdata.io) |
| Only a CV | [JSON Resume](https://jsonresume.org), or [RenderCV](https://github.com/rendercv/rendercv) for a PDF |
| Django | [yamdl](https://pypi.org/project/yamdl) |
| Changes many times a day, by many people or programs | A database |

## Side by side

Most of the parts of fiche exist elsewhere. What it adds is the combination, for Python: one model for files in several formats, links between them, safe edits, and readable commits. These tools come closest:

| | You describe the data in | Files | What you use it for |
| --- | --- | --- | --- |
| **fiche** | Python, with Pydantic | YAML, TOML, JSON, CSV, text, Markdown | Check, load, edit, convert and export records |
| **Astro's content collections** | JavaScript or TypeScript | Markdown, JSON, YAML, TOML. CSV with a parser that you add. | Load and query records in an Astro site |
| **Decap CMS** | A YAML file | Markdown, YAML, TOML, JSON | Edit records with forms, on a page of your website |
| **Frictionless** | A Table Schema, in Python or a file | CSV, Excel, JSON, SQL and others | Describe, extract, check and transform tables |
| **yamdl** | Python, with Django's models | YAML, Markdown | Query files with Django, as if they were in the database |
| **Pydantic YAML Validator** | Python, with Pydantic | YAML | See mistakes while you type, or in CI |
| **check-jsonschema** | JSON Schema | JSON, YAML and others | Check files in a Git hook or in CI |

## The differences that matter

- **Pydantic alone** is enough to load a file and check each record. fiche adds what you would write around it: finding the files, naming the line of a mistake, rules between records, such as unique IDs and links, and changing a file without losing its comments.
- **Astro's content collections** are the closest in idea. They have typed collections, queries and references, and help in the editor too, but need the Astro framework. They read your files, and don't change them.
- **Decap CMS** is for people who don't want to see a file. It saves each change as a commit, and can add steps for review. Its rules belong to its own forms. fiche starts from the file, and checks it however it was changed.
- **Frictionless** is about tables, and also handles data that doesn't fit in memory. It knows foreign keys too. Choose fiche if your records are nested, have long texts, or if your code already uses Pydantic.
- **Pydantic YAML Validator** also runs your Python validators as you type, which fiche can't: its suggestions come from a JSON Schema, and `fiche check` runs the validators. It covers YAML, and doesn't change or export records.
- **csv-diff** also describes changes between records, for two CSV, TSV or JSON files, without a model.

This comparison comes from each project's documentation, in December 2026 and January 2027. The tools weren't installed and tried. Is something wrong or out of date? [Open an issue](https://github.com/valentincalomme/fiche/issues).
