# Commit messages

`fiche describe` compares the records in your files with those in Git, and says what changed:

``` yaml title="data/projects/personal.yaml"
--8<-- "tests/usage/guides/commits/data/projects/personal.yaml"
```

``` console
$ fiche describe
Update projects: 1 added, 1 changed

projects:
+ garden-log
~ recipe-site
    status: active -> finished
```

| Sign | Meaning |
| --- | --- |
| `+` | Added |
| `-` | Removed |
| `~` | Changed, with the old and new value of each field |
| `a -> b` | Only the ID changed |

It compares records and not lines. Sorting a file, or converting it to another format, gives "same records".

## Commit

<img src="../assets/recordings/commit.gif" alt="A terminal, where fiche commit writes a message that says which project changed, and that its status went from active to finished.">

``` console
$ fiche commit -m "The recipe site is done"
Update projects: 1 added, 1 changed

The recipe site is done

projects:
+ garden-log
~ recipe-site
    status: active -> finished
$ git log -1 --format=%B
Update projects: 1 added, 1 changed

The recipe site is done

projects:
+ garden-log
~ recipe-site
    status: active -> finished

```

- It commits all changes in your data files and nothing else. Other files, even staged ones, are left for another commit.
- `-m` adds a note about why, which only you can know.
- Invalid data isn't committed.
- All collections have to be in the same Git repository.

## Encrypted files

A tool such as [git-crypt](https://github.com/AGWA/git-crypt) encrypts files in Git and leaves them readable on your computer. Git doesn't encrypt commit messages, so for those files the message only has counts, without IDs, names or values:

``` text
Update people: 1 added, 1 changed

people:
1 added, 1 changed in encrypted files
```

- fiche hides the records of every file that has a `filter` in `.gitattributes`, except for Git LFS. It can't tell what other filters do.
- [Private data](../cookbook/private-data.md) shows how to set up git-crypt.
- Your own note and the name of the collection are still readable.

## Describe a branch

`--since` compares with any commit or branch, for example for the text of a pull request:

``` sh
fiche describe --since main
```

## How records are recognised

A changed record can only be recognised if something identifies it: its `key`, else its `unique` fields. A Markdown file without either is recognised by its path. Any other record that changes is shown as one removed and one added.

- **A new ID** is only recognised if nothing else about the record changed, and no other record has the same content.
- **A value of more than 60 characters** is cut off in the message.
- **A field with an empty value** is shown as `(none)`.
- **An earlier version that can't be read,** for example because of a mistake in YAML, can't be compared. `fiche describe` then stops. Commit that repair with `git commit`.
