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

## What is different

Most of the parts exist elsewhere. `fiche` combines them for Python: one model for files in several formats, links between them, safe edits, and readable commits.

- **Astro's content collections** are the closest in idea. They have typed collections, queries and references, but need the Astro framework and models in JavaScript.
- **Pydantic YAML Validator** is the closest in Python. It also runs your Python validators as you type, which `fiche` can't. It only covers YAML, and doesn't load, change or export records.
- **csv-diff** also describes changes between records, for two CSV, TSV or JSON files, without a model.

This comparison comes from each project's documentation in December 2026. The tools weren't installed and tried.

## Limits

- Every command reads every file. Only files from [other repositories](../guides/other-repositories.md) are kept in a cache.
- Changing a record in Python doesn't change its file.
- CSV files get no help in the editor.
- An import can skip records that you already have, but not update them.
- History per record comes from Git alone, and only has what you committed. See [History of a record](../guides/history.md).
- It is young. Until version 1.0, a new middle number, such as 0.2.0, can change how something works.
