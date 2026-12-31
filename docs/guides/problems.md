# Problems and solutions

A line from `fiche check` names the file, the record, the field, and what is wrong. In YAML files, the line is where the record starts. `(fixable)` at the end means that `fiche check --fix` can solve it.

## In the data

| Message | Solution |
| --- | --- |
| `Field required` | Add the field, or give it a default in the model |
| `Extra inputs are not permitted` | The field has a typo, or the model doesn't have it yet |
| `Input should be ...` | The value doesn't fit the model. In YAML, text that looks like a number needs quotes. |
| `is already used in` | Two records have the same `key` or `unique` values |
| `is written twice` | A record, or the header of a CSV file, has this field twice. Remove one of them. |
| `missing (fixable)` | The ID can be made. Run `check --fix`. |
| `missing, and can't be made without` | Fill in the fields that the ID is made from |
| `is not in skills` | The link points to a record that doesn't exist. Correct it, or run [`fiche prune`](rename-delete.md#clean-up-after-deleting-by-hand). |
| `is not used by any record` | The collection has `must_be_referenced`. Refer to the record, or delete it. |
| `not sorted by` | Run `check --fix` |
| `default not written out` | Run `check --fix` |

## In the files

| Message | Solution |
| --- | --- |
| `no files match` | `files` or `root` is wrong, or the files have another extension |
| `no top-level entry` | The file lacks the entry that `at` names |
| `unsupported file type` | `files` also matches another kind of file. Make it narrower, such as `*.yaml`. |
| `is not UTF-8 text` | Save the file again with UTF-8 as its encoding. In Excel, choose "CSV UTF-8". If the file is [encrypted](../cookbook/private-data.md), unlock it. |
| `separated by semicolons` | Excel does this in many regions. Replace them with commas, or choose another list separator in the settings of your computer and save again. |
| `its class needs exactly one field` | A `.txt` file has one value per line. Use another format for records with more fields. |
| `has more cells than the header` | Often a comma in a CSV value without quotes around it |

## From commands

| Message | Solution |
| --- | --- |
| `pass --store FILE.py, or add this to pyproject.toml` | Run the command from the folder with `pyproject.toml`, or add the setting |
| `is not in the Store, so it would not be checked` | Give the `Collection` to your `Store` |
| `is not in a Store, so it would not be checked` | Put `@store.collection` above the class. If it's only a part of a record, extend `BaseModel` and not `Record`. |
| `say which file new records go to` | Pass `--file`, or set `new_records` |
| `fix the data first` | `describe` and `commit` only work on valid data |
| `has comments, which would be lost` | Convert without them by adding `--drop-comments` |
| `these records still refer to it` | Change those records first, or choose another [`on_delete`](rename-delete.md#say-what-a-deletion-does) |
| `can't be fixed automatically`, `can't be changed automatically` | The rest of the line says why. Make this change by hand. |

## Python can't find my module

The commands run your Python file, so everything it imports must be installed in the same environment as `fiche`. With uv, use `uv run fiche`, and not `uvx fiche`.
