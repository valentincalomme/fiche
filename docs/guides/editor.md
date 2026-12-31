# Suggestions in VS Code

``` console
$ fiche vscode
skills: data/skills.yaml
projects: data/projects/**/*.yaml
certifications: skipped, only JSON, YAML and TOML files get editor support
links: data/links/**/*.yaml
notes: skipped, only JSON, YAML and TOML files get editor support
```

Run it from the folder that you open in VS Code. Your editor then suggests field names and allowed values, shows descriptions, and underlines mistakes as you type.

| Format | What you need |
| --- | --- |
| JSON | Nothing |
| YAML | The [YAML extension](https://marketplace.visualstudio.com/items?itemName=redhat.vscode-yaml) by Red Hat |
| TOML | The [Tombi extension](https://marketplace.visualstudio.com/items?itemName=tombi-toml.tombi) |
| CSV, TSV, JSONL, text, Markdown | Not supported |

## What it writes

- `.vscode/schemas/` holds a [JSON Schema](https://json-schema.org) for each collection, made from your model.
- `.vscode/settings.json` connects them to your files. Your other settings stay. If the file has comments, it's left alone, and the command prints what to add.
- `tombi.toml` does the same for TOML files. If you edited an entry that fiche wrote there, it's left alone, and the command asks you to remove it.

The data has to be inside this folder. With [several stores](stores.md), each schema has the name of its store in front, such as `prod.links`.

Commit these files if other people edit the data too.

## After you change a class

Run the command again, or your editor marks a new field as a mistake. `--check` tells you when that's needed. It writes nothing, and exits with 1 if a file is out of date:

``` console
$ fiche vscode --check
up to date
$ perl -pi -e 's/^class Skill\(Record\):/$&\n    level: int = 1/' cv.py
$ fiche vscode --check
.vscode/schemas/skills.json: out of date
run `fiche vscode` to update
$ fiche vscode > /dev/null
$ fiche vscode --check
up to date
```

If you commit the files, let a [git hook](ci.md#before-every-commit) or CI run `fiche vscode --check` too, next to `fiche check`. A new version of Pydantic can also change the schemas.

## Tidy a file when you save it

VS Code can't run a command on save by itself. The [Run on Save](https://marketplace.visualstudio.com/items?itemName=emeraldwalk.RunOnSave) extension can. Add this to `.vscode/settings.json`, with the folder of your own data in `match`:

``` json
"emeraldwalk.runonsave": {
  "commands": [
    {
      "match": "[\\\\/]data[\\\\/]",
      "cmd": "uv run fiche check --fix \"${file}\"",
      "autoShowOutputPanel": "error"
    }
  ]
}
```

Each save now sorts the records of that file, and adds missing IDs and defaults, [where the collection asks for it](tidy.md). Your other files stay as they are. If the file has a problem that fiche can't fix, the output panel opens and shows it.

Without uv, leave out `uv run`, and install fiche where VS Code can find it.

## What it can't see

An editor only knows the schema. It can't find duplicates, broken links, missing headings, or anything that a Python validator checks. [`fiche check`](ci.md) finds those.

Other editors that use the same language servers can use the schemas too, but `fiche` only writes the settings for VS Code. The schemas were tested with the YAML and JSON language servers and with Tombi, but not inside VS Code itself.
