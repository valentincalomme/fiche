# Problems and solutions

This page has every error and warning of fiche, with what to do about it. Search it for a part of the message that doesn't have your own names in it.

A line from `fiche check` names the file, the record, the field, and what is wrong. In YAML files, the line is where the record starts. `(fixable)` at the end means that `fiche check --fix` can solve it.

## In the data

The first three come from Pydantic, which has [a page about each of its messages](https://docs.pydantic.dev/latest/errors/validation_errors/).

| Message | Solution |
| --- | --- |
| `Field required` | Add the field, or give it a default in the model |
| `Extra inputs are not permitted` | The field has a typo, or the model doesn't have it yet |
| `Input should be` | The value doesn't fit the model. In YAML, text that looks like a number needs quotes. |
| `is already used in` | Two records have the same `Key` or `Unique` values |
| `the same record` | The collection has `unique=True`, and two records are identical. Remove one. |
| `is written twice` | A record, or the header of a CSV file, has this field twice. Remove one of them. |
| `missing (fixable)` | The ID can be made. Run `check --fix`. |
| `missing, and can't be made without` | Fill in the fields that the ID is made from |
| `is not in skills`, `did you mean` | The link points to a record that doesn't exist. Correct it, or run [`fiche prune`](rename-delete.md#clean-up-after-deleting-by-hand). |
| `is not used by any record` | The collection has `must_be_referenced`. Refer to the record, or delete it. |
| `not sorted by` | Run `check --fix` |
| `default not written out` | Run `check --fix` |
| `found '## Outcome' where '## Result' should be` | The text needs [other headings](markdown.md#require-headings), in this order |
| `'## Result' is missing` | Add this heading |

## In the files

| Message | Solution |
| --- | --- |
| `no files match` | The pattern or the folder of the store is wrong, or the files have another extension |
| `no top-level entry` | The file lacks the entry that `at` names |
| `unsupported file type` | The pattern also matches another kind of file. Make it narrower, such as `*.yaml`. |
| `is not UTF-8 text, save the file as UTF-8` | Save the file again with UTF-8 as its encoding. In Excel, choose "CSV UTF-8". If the file is [encrypted](../cookbook/private-data.md), unlock it. |
| `the columns are separated by semicolons` | Excel does this in many regions. Replace them with commas, or choose another list separator in the settings of your computer and save again. |
| `has more cells than the header` | Often a comma in a CSV value without quotes around it |
| `each line of a text file is one value, so its class needs exactly one field` | Use another format for records with more fields |
| `expected a list or a mapping, found` | The file, or the entry that `at` names, holds a single value. Write records there. |
| `expected fields in the front matter, found` | Write `name: value` lines between the two `---` lines of the Markdown file |
| `is in the front matter, but holds the text below it` | This field is the `body`. Take it out of the front matter. |
| `at= doesn't apply to Markdown files` | Leave `at` out, or keep Markdown files out of the pattern |

Anything else after the name of a file comes from the reader of that format, such as `while parsing a flow sequence`. It means that the file isn't valid YAML, TOML, JSON or CSV, and says where.

## When a command starts

| Message | Solution |
| --- | --- |
| `pass --store FILE.py, or add this to pyproject.toml` | Run the command from the folder with `pyproject.toml`, or add the setting |
| `is not a Python file` | Correct the path in `pyproject.toml` or after `--store` |
| `choose one with --store` | The file has [several stores](stores.md#which-store-a-command-uses). Add the name of one. |
| `has no Store called` | Correct the name after the colon |
| `defines no Store or Collection` | Make a `Store` in this file, or import it there |
| `is not in the Store, so it would not be checked` | Give the `Collection` to your `Store` |
| `is not in a Store, so it would not be checked` | Put `@store.collection` above the class. If it's only a part of a record, extend `BaseModel` and not `Record`. |
| `Install it in the same environment as fiche` | [Python can't find a module](#python-cant-find-my-module) |
| `no collection called` | Use a name from the message, or see [how collections get their name](collections.md#the-name-of-a-collection) |
| `unrecognized arguments` | The command doesn't have this option. `fiche COMMAND --help` lists those that it has. |
| `--dry-run goes with --fix` | Add `--fix`. Without it, `check` changes nothing anyway. |
| `no file called` | Correct the path of the file that you gave to `check` |
| `can't use port` | Another program uses it. Choose another, or leave `--port` out. |

If your own code fails, the message names your file and the line, such as `cv.py, line 5: name 'Skil' is not defined`.

## In your models

Python stops with one of these at the class, or when the store is first used.

| Message | Solution |
| --- | --- |
| `has no field` | A setting such as `sort` or `unique` names a field that the class doesn't have. In a command, `field=value` does. |
| `but the Key of Skill is` | The setting `key` and the `Key` in the class differ. Keep one. |
| `already says how to generate` | The same, for `generate` |
| `has more than one Key` | A class has one ID. Mark the others with `Unique()`. |
| `must_be_referenced needs a key`, `generate needs a key` | Mark a field with `Key`, so that there is an ID to refer to or to make |
| `doesn't fit the pattern` | The place for new records, in `new_records`, `--file` or `--into`, has to match the pattern of the collection |
| `Key() takes a generator such as slug("name"), not` | Write `Key(slug("name"))`, and not `Key("name")` |
| `name at least one field` | `slug()` and `content_hash()` need the fields to make an ID from |
| `with parentheses` | Write `Key()` and `Unique()`, not `Key` and `Unique` |
| `has to be on the whole field` | Write `Annotated[list[str], Unique()]`. Inside the list, it would be about each item, which isn't possible. |
| `is not '*' or a heading such as '## Goal'` | Write each item of `Headings` with its `#` signs, or as `*` |
| `which isn't defined yet` | The class uses a type that doesn't exist. Define or import it. |
| `Ref() takes a model or the name of a collection` | Give `Ref` a class or a text |
| `on_delete can't be` | Choose `restrict`, `cascade` or `clear` |
| `'skills', not in this store`, `but no collection in this store has that model` | Register the class that the link points to on the same store |
| `name one of them` | Several collections share the model, so [link by name](links.md#link-by-name) |
| `which has no key` | The class that the link points to needs a `Key` |
| `two collections are called` | Set [`name`](collections.md#the-name-of-a-collection) for one of them |
| `is not a Pydantic model` | Extend `Record` or `BaseModel` |
| `in lowercase, with one dot` | Register a [file format](custom-formats.md) as `".psv"`, and not as `"psv"` or `".PSV"` |
| `a Store takes a folder, not` | Write `Store("data")`, and register each class with `@store.collection` |
| `choose one of branch, tag and rev` | [A `Git` folder](other-repositories.md#the-latest-data-or-a-version) has one version. Keep one of the three. |
| `rev takes the full ID of a commit, not` | Copy all 40 characters, which `git rev-parse COMMIT` prints |
| `only what is registered on a store can move` | [`at`](stores.md) doesn't work for collections that you gave to `Store(...)` yourself |

## With data from somewhere else

| Message | Solution |
| --- | --- |
| `can't read https://github.com/someone/blog-b` | The rest of the line comes from Git or the website. Check your connection, the address, the folder, and whether [you have access](other-repositories.md#private-repositories). |
| `has no branch`, `has no commits` | Correct the name of the branch. A new repository needs a commit first. |
| `is a file, name its folder` | `Git` takes a folder. The pattern of the collection chooses the file. |
| `an address starts with a protocol and a site` | Give `File` the whole address. For a file on this computer, use its folder as the `root`. |
| `needs a connector of its own` | `File` only knows `https://` and `http://`. [Write a connector](private-sources.md#write-your-own-connector) for others. |
| `has a $ that is not part of ${NAME}` | Write `$$` for a dollar sign in a header |
| `the environment variable RATES_TOKEN is not set` | [Set it](private-sources.md#give-it-the-secret), also in CI. An empty one doesn't count. |
| `has characters that a header can't have` | The environment variable has a line break or a special character in it. Set it again. |
| `the site gave a wrong answer` | Try again later. The address may also be that of something else than a website. |
| `is not the name of a file, add one such as file="data.csv"` | The address doesn't end with one, so [choose a name](sources.md#a-file-at-an-address) |
| `sha256 takes 64 characters` | Copy the whole hash |
| `has changed, its sha256 is now` | Look at [what changed](sources.md#how-fresh-the-data-is). If it's fine, use the new hash. |
| `this is a web page and not a data file` | The address needs [a login](private-sources.md#which-header), or is that of a page about the file |
| `comes from somewhere else, so it can only be read`, `needs files of your own` | fiche doesn't change files outside of your project that it downloaded. Make the change where they come from. |
| `has no history here` | For a Git repository, run `fiche log` there. Other places have no history. |

## When a command changes records

| Message | Solution |
| --- | --- |
| `fix these first` | The command needs valid data, sometimes only that of the collection that it names. Run `fiche check`. |
| `nothing was added`, `nothing was changed`, `nothing was converted` | The lines below it say why |
| `can't be fixed automatically`, `can't be changed automatically` | [The rest of the line says why](#why-a-file-cant-be-changed) |
| `there is no place for` | The [file format](custom-formats.md#any-other-format) can't get more fields. Write the value yourself, or convert the files. |
| `should look like field=value` | Write the name of the field, an equals sign and the value |
| `say which file new records go to` | Pass `--file`, or set `new_records` |
| `would hold more than one record` | Each record needs a file of its own here. Choose a path with a field that differs, such as `{id}`. |
| `can't be used in a file name` | The value has a character such as `/` or `:`, or is empty. Name the files after another field. |
| `should look like theirs=ours` | Write `--map` with the name in the other file first |
| `the editor 'nano' failed, set EDITOR to another` | Set the variable `EDITOR` to a program that you have |
| `has no key to find a record by` | Give the class a `Key` |
| `has no record`, `has several records` | Correct the ID. If several have it, `fiche check` shows where. |
| `is the key, change it with` | Use [`fiche rename`](rename-delete.md#change-an-id), which also changes the links |
| `is not in its file yet, add it with` | Run `fiche check --fix` first, which writes the ID down |
| `can't be used:` | The new ID doesn't fit the type of the field |
| `is already called that` | The old and the new ID are the same |
| `already has a record` | Choose another ID |
| `already exists` | A file with the new name is there. Move or remove it. |
| `nothing was deleted, because these records still refer to it` | Change those records first, or choose another [`on_delete`](rename-delete.md#say-what-a-deletion-does) |
| `also holds` | The file has another entry next to these records, and would be removed. Move that entry first. |
| `unknown format` | Choose one from the message |
| `several files would become`, `several records would go to` | Choose another place with `--into`, such as one with `{id}` |
| `is already stored that way` | There is nothing to convert |
| `has comments, which would be lost` | Convert without them by adding `--drop-comments` |
| `the new files would not hold the same data, so nothing was changed` | A last check stopped the command. Make this change by hand. Please [report it](https://github.com/valentincalomme/fiche/issues), because it can be a bug. |

## Why a file can't be changed

fiche changes text, and [refuses](tidy.md#how-files-are-changed) when it can't keep everything else as it was. The message then starts with `can't be fixed automatically` or `can't be changed automatically`, and names the reason. In each case, you can make the change by hand.

| Reason | What is in the way |
| --- | --- |
| `JSON with comments or trailing commas can only be read` | Remove them, or convert the collection to YAML |
| `a CSV cell can't hold a list or nested data` | Use another format for this collection |
| `doesn't fit on a line of a text file`, `a record without a value doesn't fit in a text file` | The value is empty, has several lines, or starts or ends with a space |
| `this file holds a single record, not a list`, `a .md file holds a single record` | A new record needs another file |
| `can't add to a YAML list written inside [ ]`, `can't reorder or remove records of a YAML list written inside [ ]` | Write each record on lines of its own, with a dash |
| `a record is not a mapping` | A record is a single value, where fields should be |
| `a record uses an anchor or tag`, `a value uses an anchor or tag`, `a list uses an anchor or tag` | A YAML anchor such as `&base`, or a tag such as `!!str` |
| `a record uses an anchor, tag or # sign` | The same, or a comment or `#` between braces |
| `is an alias`, `a record uses an alias`, `the last field of a record is an alias` | The value is `*base`, and belongs to another record |
| `a record uses << or a repeated field` | Some of its fields come from another record |
| `has a comment that would be lost`, `a comment would lose its place` | A comment inside or behind the value. Move it above the record. |
| `can't change this value` | The value is written in a way that can't be replaced, such as a block of text with a comment behind its `|` sign |
| `can't change and remove fields of a record at once`, `can't change and remove items of a list at once` | Two edits to one record or list. Make them one after the other. |
| `can't remove these fields`, `nothing would be left of a value` | The first fields of a record, or all of them |
| `a TOML list needs a name, so set at= on the collection` | TOML has no list without a name |
| `can only rewrite TOML lists written as` | The records are in one line. Give each a `[[name]]` line. |
| `can't find [settings]` | The table is written in one line, such as `settings = {a = 1}` |
| `which may be in a table of its own`, `can't find the end of` | The field is a TOML table below the record, such as `[projects.client]` |
| `TOML can't hold an empty value inside a list or table` | Leave the value out, or use another format |
| `without changing its data` | A last check found another change than the one that was meant |

## With Git

| Message | Solution |
| --- | --- |
| `fix the data first` | `describe` and `commit` only work on valid data |
| `no data files changed` | There is nothing to commit. Other files need `git commit`. |
| `the collections are in different Git repositories` | Commit them with Git, one repository at a time |
| `can't read the earlier version of` | The last commit has a file with a mistake. Commit the repair with `git commit`. |
| `git commit:` | What follows is what Git says, such as a hook that failed or a missing name and e-mail address |
| `this copy of the repository only has its latest commits` | Get the others, as the message says. See [where the history stops](history.md#where-it-stops). |
| `no commit has a record` | The ID has a typo, or the record isn't committed yet |
| `so its records can't be followed` | `fiche log` needs a `Key` |
| `left out a version of a file that can't be read` | A commit has a file with a mistake. The rest of the history is complete. |

## With other tools

| Message | Solution |
| --- | --- |
| `is outside` | Run `fiche vscode` from a folder that holds the data |
| `has comments or isn't plain JSON, so it was left alone` | Add what the message shows to `.vscode/settings.json` yourself |
| `that was edited, remove it first` | Remove that entry from `tombi.toml`, and run `fiche vscode` again |
| `was not written by this command, so it was left alone` | You have a skill of your own with this name. Rename it. |
| `is a link to another place, so nothing was changed` | `fiche skill` would change files outside of this project. Replace the link with a folder. |
| `a database in memory only works from Python` | Give `fiche sqlite` the name of a file, or use [`to_sqlite`](../cookbook/sql.md#from-python) |
| `exists and was not made by this command, so it was left alone` | Choose another file for the database |
| `can't write the database` | What follows is what SQLite says. `table ... already exists` means that the open database has it already, or that a collection is called `projects_history`. A number can also be too large for SQLite. |
| `refers to a missing row in` | Two records write the same ID in different ways, such as `1` and `1.0`. Write it the same way everywhere. |

## In your Python code

| Message | Solution |
| --- | --- |
| `problems found` | `load()` raises a [`CollectionError`](python.md#handle-problems) with everything that `fiche check` prints |
| `this record was not loaded from a file` | `source` only knows the records that `load()` returned, and no copies |
| `get() needs a collection with a key` | Use `where`, or give the class a `Key` |
| `can only export to .json or .jsonl, not` | Change the extension of the file |
| `this collection is not in the store` | The `Collection` belongs to another store, such as the one before `at` |

## On the page of `fiche edit`

| Message | Solution |
| --- | --- |
| `Nothing was saved. Look at` | The fields that it names have a message of their own |
| `This field is required` | Fill it in |
| `Nothing was saved. Say which file the record goes to.` | Choose a file at **Save in**, or type the name of a new one |
| `changed in the file meanwhile. Reload the page.` | Someone or something else changed this field. Reload to see the new value, and make your change again. |
| `is no longer in the files. Reload the page.` | The record was removed or got another ID |
| `fiche doesn't answer. Is it still running in your terminal?` | Start `fiche edit` again, and open the new address |
| `You have changes that are not saved. Leave again to lose them.` | Save first, or leave again |
| `open http://127.0.0.1:8000/ instead` | Use the address that the command prints |
| `this comes from another website`, `only the page itself can save` | Only the page can use this server. For a script, use [`fiche set`](rename-delete.md#change-a-field). |
| `there is nothing here`, `can't read this request`, `this request is too large` | The same. The page never sends such a request. |

## Python can't find my module

The commands run your Python file, so everything it imports must be installed in the same environment as `fiche`. With uv, use `uv run fiche`, and not `uvx fiche`.
