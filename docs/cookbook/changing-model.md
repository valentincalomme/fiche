# A model that changes

You have records, and the model needs another field, another name or a stricter type. Change the model, let `fiche check` list the records that no longer fit, and correct them in the same commit.

The examples change the links of [the demo](../start/demo.md), in a store of their own:

``` python title="links.py"
--8<-- "tests/usage/cookbook/changing-model/step1/links.py"
```

## Add a field

`language` is new. It has a default, so every old record is still valid:

``` console
$ fiche check --store links.py
1 collection, 3 records, no problems
```

If every record should say its language, write the default into the files, and correct the ones that differ:

``` console
$ fiche populate links --store links.py
changed data/links/python.yaml
changed data/links/web.yaml
$ fiche describe --store links.py
Tidy links files, same records
```

The description is empty of changes, because the records mean the same as before. After that, you can remove the default from the model, which makes the field required for new records.

``` console
$ git commit -qam "Write out defaults"
```

## Change a default

Do it in this order, or old records change their meaning without anyone noticing:

1. Run `fiche populate`, which writes the old default into the records that rely on it.
2. Change the default in the model.

If that happens more often, set [`populate_defaults`](../guides/tidy.md#writing-defaults) on the class.

## Rename a field

fiche has no command for this. Replace the name in your files with your editor, or in YAML with a small command:

``` python title="links.py"
--8<-- "tests/usage/cookbook/changing-model/step2/links.py"
```

``` console
$ fiche check --store links.py
data/links/python.yaml: record 1 (line 1): topic: Field required
data/links/python.yaml: record 1 (line 1): category: Extra inputs are not permitted
data/links/python.yaml: record 2 (line 6): topic: Field required
data/links/python.yaml: record 2 (line 6): category: Extra inputs are not permitted
data/links/web.yaml: record 1 (line 1): topic: Field required
data/links/web.yaml: record 1 (line 1): category: Extra inputs are not permitted
6 problems found
$ perl -pi -e 's/^( *)category:/$1topic:/' data/links/*.yaml
$ fiche check --store links.py
1 collection, 3 records, no problems
```

A `Record` doesn't accept unknown fields, so each record that still has the old name is reported.

``` console
$ git commit -qam "Rename category to topic"
```

## Make a type stricter

Replacing `str` with a `Literal` finds every spelling that you didn't intend:

``` python title="links.py"
--8<-- "tests/usage/cookbook/changing-model/step3/links.py"
```

``` console
$ fiche check --store links.py
data/links/web.yaml: record 1 (line 1): topic: Input should be 'python' or 'websites'
1 problem found
```

## Pitfalls

- **Changing the model and the data in separate commits.** The commit in between is invalid, and a check on it fails.
- **Adding a required field with an invented value.** `unknown` in twenty records looks like data. Make the field optional until you know.
- **Forgetting the editor.** Run `fiche vscode` again, or it keeps suggesting the old names.
