# When to use something else

`fiche` suits several lists that you edit by hand, keep in Git and use in more than one place. For other cases there are better tools.

| Your situation | Better choice |
| --- | --- |
| One small list | Pydantic and a few lines of Python |
| Only YAML, and you mainly want help in your editor | [Pydantic YAML Validator](https://github.com/tangkong/pydantic-yaml-validator) |
| You already have a JSON Schema and only want a check | [check-jsonschema](https://check-jsonschema.readthedocs.io) |
| A site built with Astro | [Astro's content collections](https://docs.astro.build/en/guides/content-collections/) |
| Only a CV | [JSON Resume](https://jsonresume.org), or [RenderCV](https://github.com/rendercv/rendercv) for a PDF |
| Django | [yamdl](https://pypi.org/project/yamdl) |
| Changes many times a day, by many people or programs | A database |

## Where fiche stops

fiche manages data that is mostly static, in files that a person can read, and edit by hand if need be. Python, a command or a web page can help with that, but the file is always enough.

One question tells whether something fits: **could you save the data as a file in your project, open it in a text editor, and use it the same way?** That also holds for data [from somewhere else](../guides/sources.md). It only skips the copy.

The data also has to fit in memory, because fiche reads all of it each time. That gives you checks across all records, and plain Python lists to work with.

| | fiche does this | Something else does this |
| --- | --- | --- |
| **Formats** | Text that Git shows line by line, such as YAML, CSV and Markdown | Parquet, Excel and SQLite files as a source. SQLite is only something that fiche makes. |
| **Where files are** | In your project, a folder, a Git repository, or at an address | Rows of a database, or the pages of an API |
| **Logging in** | Headers for websites, and the login of Git | Signing in through a browser, renewing tokens, and storing secrets |
| **Cloud storage** | A place to plug in a connector of a few lines | A connector for each provider, with its library |
| **Size** | What fits in memory, and in a pull request | Reading in parts, indexes and queries on disk |
| **How often it changes** | Now and then, such as prices, people and posts | All the time, such as stock, orders and measurements |
| **Who changes it** | You, in your own files | The owner, in files elsewhere |
| **Fresh data** | Looks when a program runs | Runs by itself, or keeps two places in sync |

If your data is in a database or an API, let a small script save it as a CSV file, in your project or in a repository of its own. That file can then be read, compared and corrected, and fiche takes over from there. Without that step, read the database directly and check the rows with Pydantic.

## What is different

Most of the parts exist elsewhere. `fiche` combines them for Python: one model for files in several formats, links between them, safe edits, and readable commits.

- **Astro's content collections** are the closest in idea. They have typed collections, queries and references, but need the Astro framework and models in JavaScript.
- **Pydantic YAML Validator** is the closest in Python. It also runs your Python validators as you type, which `fiche` can't. It only covers YAML, and doesn't load, change or export records.
- **csv-diff** also describes changes between records, for two CSV, TSV or JSON files, without a model.

This comparison comes from each project's documentation in December 2026. The tools weren't installed and tried.

## Limits

- Every command reads every file. Only files from [somewhere else](../guides/sources.md) are kept in a cache.
- Changing a record in Python doesn't change its file.
- CSV files get no help in the editor.
- An import can skip records that you already have, but not update them.
- History per record comes from Git alone, and only has what you committed. See [History of a record](../guides/history.md).
- It is young. Until version 1.0, a new middle number, such as 0.2.0, can change how something works.
