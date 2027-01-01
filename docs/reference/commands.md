---
example: false
---

# Commands

Every command reads your classes from the Python file named in `pyproject.toml`:

``` toml
[tool.fiche]
store = "cv.py"
```

`--store FILE.py` uses another file, and `--store FILE.py:NAME` one store of [several](../guides/stores.md). All commands accept it. `fiche --version` prints the version, and the end of `fiche --help` says where the [guide for AI agents](../guides/agents.md#models-and-code) is.

They exit with 0 if all is well, 1 if the data has problems or nothing could be done, and 2 if the command itself was wrong.

`NAME` is the [name of a collection](../guides/collections.md#the-name-of-a-collection), such as `projects`.

## `fiche check`

`fiche check [FILE ...]` validates every file. It prints each problem and how many there are, or how much it checked if there are none.

With file names, it only changes and reports those. It still reads all the others, to find links and repeated IDs. A file that belongs to no collection is skipped.

| Option | Meaning |
| --- | --- |
| `--fix` | First sort records, add missing IDs and write defaults, where the collection asks for it |
| `--dry-run` | With `--fix`, show the changes without writing them |
| `--format` | `text` (default), or `github` to show problems on the files in a pull request, without a summary |

See [Keep files tidy](../guides/tidy.md) and [Git hooks and CI](../guides/ci.md).

## `fiche sort`

`fiche sort [NAME ...]` only sorts the records in each file. Without names, it does so for all collections.

| Option | Meaning |
| --- | --- |
| `--dry-run` | Show the changes without writing them |

## `fiche populate`

`fiche populate [NAME ...]` writes out every default that isn't in the files yet, even if the collection doesn't ask for it.

| Option | Meaning |
| --- | --- |
| `--dry-run` | Show the changes without writing them |

## `fiche add`

`fiche add NAME [FIELD=VALUE ...]` adds a record, and asks for the fields that you don't give.

| Option | Meaning |
| --- | --- |
| `--file` | The file to add it to. By default, `new_records` or the collection's only file. |
| `--no-input` | Never ask. A missing field is an error. |
| `--dry-run` | Show the change without writing it |

See [Add and import records](../guides/add.md).

## `fiche import`

`fiche import NAME FILE` adds the records of another file, in any supported format.

| Option | Meaning |
| --- | --- |
| `--at` | The top-level entry that holds the records |
| `--map` | `THEIRS=OURS` renames a field, and `THEIRS=` leaves it out. Can be repeated. |
| `--on-duplicate` | `error` (default) stops the import, and `skip` leaves out records that you already have |
| `--file` | The file to add them to, as for `add` |
| `--dry-run` | Show the changes without writing them |

## `fiche convert`

`fiche convert NAME` changes the format or layout of a collection's files. It needs `--to` or `--into`.

| Option | Meaning |
| --- | --- |
| `--to` | A format such as `yaml`. Files keep their names. |
| `--into` | One file for all records, or a path such as `projects/{id}.yaml` for one each |
| `--drop-comments` | Also convert files that have comments, and lose those |
| `--dry-run` | Show the changes without writing them |

See [Change format or layout](../guides/convert.md).

## `fiche set`

`fiche set NAME KEY FIELD=VALUE [FIELD=VALUE ...]` changes fields of one record. `FIELD=` removes a field.

| Option | Meaning |
| --- | --- |
| `--dry-run` | Show the change without writing it |

See [Change and delete](../guides/rename-delete.md#change-a-field).

## `fiche edit`

Opens a page in your browser where you can add, change and delete records. It runs on your own computer until you press Ctrl+C.

| Option | Meaning |
| --- | --- |
| `--port` | Where the page is. By default, any free port. |
| `--no-browser` | Only print the address of the page |

See [Edit in your browser](../guides/edit.md).

## `fiche rename`

`fiche rename NAME OLD NEW` changes a record's key, every link to it, and its file name if that is the key.

| Option | Meaning |
| --- | --- |
| `--yes` | Don't ask first |
| `--dry-run` | Show the changes without writing them |

## `fiche delete`

`fiche delete NAME KEY [KEY ...]` deletes records, and follows `on_delete` for those that refer to them.

| Option | Meaning |
| --- | --- |
| `--yes` | Don't ask first |
| `--dry-run` | Show the changes without writing them |

See [Change and delete](../guides/rename-delete.md).

## `fiche prune`

Follows `on_delete` for links that broke because you removed a record by hand, and deletes unused records of `must_be_referenced` collections. Exits with 1 if some links are left for you.

| Option | Meaning |
| --- | --- |
| `--yes` | Don't ask first |
| `--dry-run` | Show the changes without writing them |

## `fiche export`

`fiche export FOLDER` writes each collection to `FOLDER/NAME.json`.

| Option | Meaning |
| --- | --- |
| `--format` | `json` (default) or `jsonl` |
| `--with-source` | Add a `_source` with the file and position of each record |

Fields of the type `SecretStr` are written as asterisks. The output names them, such as `keys: token is hidden`. See [Secret values](../guides/python.md#secret-values).

See [A website from your data](../cookbook/website.md).

## `fiche sqlite`

`fiche sqlite FILE` writes all collections to a SQLite database, and replaces an earlier one.

| Option | Meaning |
| --- | --- |
| `--with-source` | Add the columns `_file` and `_position` |
| `--with-history` | Add tables with every version of each record, from Git |

Like an export, it hides [secret values](../guides/python.md#secret-values) and says which.

See [Questions in SQL](../cookbook/sql.md).

## `fiche vscode`

Sets up suggestions and errors for VS Code in the current folder.

| Option | Meaning |
| --- | --- |
| `--check` | Write nothing, list the files that are out of date, and exit with 1 if there are any |

See [Suggestions in VS Code](../guides/editor.md).

## `fiche skill`

Writes instructions for AI agents to `.agents/skills` and `.claude/skills`.

| Option | Meaning |
| --- | --- |
| `--check` | Write nothing, list the files that are out of date, and exit with 1 if there are any |

See [Coding agents](../guides/agents.md).

## `fiche log`

`fiche log NAME KEY` shows the commits in which a record was added, changed, renamed or removed, the latest first. See [History of a record](../guides/history.md).

## `fiche describe`

Prints a commit message for the changes in your data.

| Option | Meaning |
| --- | --- |
| `--since` | The commit or branch to compare with (default: `HEAD`) |
| `--note` | A line on why the data changed. Also `-m`. |

## `fiche commit`

Commits all changes in the data files, and nothing else, with that message.

| Option | Meaning |
| --- | --- |
| `--note` | A line on why the data changed. Also `-m`. |

See [Commit messages](../guides/commits.md).
