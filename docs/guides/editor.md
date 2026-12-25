# Suggestions in VS Code

``` console
$ fiche vscode
projects: data/projects/**/*.yaml
certifications: skipped, only JSON, YAML and TOML files get editor support
skills: data/skills.yaml
links: data/links/**/*.yaml
notes: skipped, only JSON, YAML and TOML files get editor support
```

Run it from the folder that you open in VS Code. Your editor then suggests field names and allowed values, shows descriptions, and underlines mistakes as you type.

| Format | What you need |
| --- | --- |
| JSON | Nothing |
| YAML | The [YAML extension](https://marketplace.visualstudio.com/items?itemName=redhat.vscode-yaml) by Red Hat |
| TOML | The [Tombi extension](https://marketplace.visualstudio.com/items?itemName=tombi-toml.tombi) |
| CSV, TSV, JSONL, Markdown | Not supported |

## What it writes

- `.vscode/schemas/` holds a [JSON Schema](https://json-schema.org) for each collection, made from your model.
- `.vscode/settings.json` connects them to your files. Your other settings stay. If the file has comments, it's left alone, and the command prints what to add.
- `tombi.toml` does the same for TOML files.

Commit these files if other people edit the data too. Run the command again after you change a model or a pattern.

## What it can't see

An editor only knows the schema. It can't find duplicates, broken links, missing headings, or anything that a Python validator checks. [`fiche check`](../ci.md) finds those.

Other editors that use the same language servers can use the schemas too, but `fiche` only writes the settings for VS Code. The schemas were tested with the YAML and JSON language servers and with Tombi, but not inside VS Code itself.
