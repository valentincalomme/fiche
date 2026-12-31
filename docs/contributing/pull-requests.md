---
example: false
---

# Commits and pull requests

A pull request makes one change that you can describe in one sentence. Start it from `main`, not from another open pull request.

## Titles and commits

Pull requests are squashed: each becomes one commit on `main`, with the title as its first line. So the title and every commit have the same format:

``` text
feat: show the line number of problems in YAML files

In a long file, "record 40" means counting. The line is also what
GitHub needs to show the problem in the right place.
```

The first line is `type: description`, with at most 72 characters. The description starts with a verb in lowercase, and has no period. Put an exclamation mark before the colon if the change breaks something for users.

| Type | Use it when |
| --- | --- |
| `feat` | Users can do something new |
| `fix` | Something that was wrong for users now works |
| `perf` | It does the same, but faster or with less memory |
| `refactor` | The code changed, but what it does stayed the same |
| `docs` | Only documentation changed |
| `test` | Only tests changed |
| `build` | The package, its dependencies or the way it is built changed |
| `ci` | The workflows on GitHub changed |
| `chore` | Nothing above fits |

## Changelog entries

If users will notice the change, describe it for them in the same pull request, with `just change added 12`. That makes a file in `changes/`, named after the pull request. A `feat`, `fix`, `perf` or breaking change needs one. `just changes` shows the result.

| Kind | Starts with | Example |
| --- | --- | --- |
| `added` | Add | Add `fiche prune`, which cleans up after records that were removed by hand. |
| `changed` | Any verb | Show the ID that `fiche add` made. |
| `deprecated` | Deprecate | Deprecate `--fast`. Use `--level 1` instead. |
| `removed` | Remove | Remove support for Python 3.11. |
| `fixed` | Fix | Fix the order of records without a date. |
| `security` | Fix | Fix writing files outside the collection's folder. |

An entry is one line of at most 250 characters that ends with a period.

## What belongs where

| Place | What it holds |
| --- | --- |
| Commit | Why this step was made |
| Pull request | The whole change, what you rejected, and how you tested it |
| Changelog entry | What users will notice, in their words |
| Documentation | How to use fiche now |
| [Design decisions](decisions.md) | A choice that shapes later work and is costly to reverse |
| Code comment | The reason for a line that someone could "improve" by mistake |
