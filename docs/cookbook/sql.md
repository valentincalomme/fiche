# Questions in SQL

How many projects use each skill? Which skills appear only in finished projects? You can answer that in Python, but joins and totals are shorter in SQL.

## Make a database

<img src="../assets/recordings/sqlite.gif" alt="A terminal, where fiche sqlite writes the files to a database, and a query counts how many projects use each skill.">

``` console
$ fiche sqlite build/cv.db
build/cv.db: skills (2), projects (2), certifications (2), links (3), notes (1)
```

Every collection becomes a table of a new [SQLite](https://sqlite.org) database. It only goes one way: the files stay the source, and the database is rebuilt each time. Changes made in it are lost, so keep it out of Git.

``` pycon
>>> import sqlite3
>>> database = sqlite3.connect("build/cv.db")
>>> query = """
...     SELECT skills.name, count(*)
...     FROM projects_skills
...     JOIN skills ON skills.id = projects_skills.target
...     GROUP BY skills.id ORDER BY 2 DESC
... """
>>> database.execute(query).fetchall()
[('Python', 2), ('Markdown', 1)]
>>> database.close()
```

## What the tables look like

| In your model | In the database |
| --- | --- |
| `Key` | Primary key |
| `Unique` | Unique constraint. `unique=True` has none, because SQLite treats empty values differently. |
| `Ref` | Foreign key, with an index |
| A list of `Ref` | JSON text, and also a table such as `projects_skills` with `record`, `position` and `target`. `target` has an index. |
| Lists and nested models | JSON text, which SQLite's JSON functions can read |
| A field that can't be `None` | `NOT NULL` |
| `Literal` or `Enum` | A `CHECK` for the fixed values, such as `status IN ('active', 'finished')` |
| `ge`, `gt`, `le` and `lt` on numbers | A `CHECK` for the limit, such as `level >= 1` |
| Dates | Text such as `2026-02-01`, which sorts correctly |
| `bool` | `1` or `0` |

A column has the name of the field in the class, also if the files use an [alias](../guides/collections.md#stricter-or-looser-models). A `computed_field` has no column. A field that can hold several kinds of values has a column without a type. The extra table for a list needs a `Key` on the class with the list.

The indexes keep it fast to look up what refers to a record, such as the projects that use a skill. Keys and unique constraints have one too, because SQLite makes those itself.

Other rules are not carried over, because SQLite can't check them in the same way. Those are patterns, lengths, `multiple_of`, limits on dates and `Decimal`, your own validators, and the rules of a field that can hold several kinds of values, such as `int | str`.

`--with-source` adds the columns `_file` and `_position`.

## From Python

`to_sqlite` takes the same path. It also takes an open connection, for a database that only exists in memory:

``` pycon
>>> database = sqlite3.connect(":memory:")
>>> store.load().to_sqlite(database)
>>> database.execute("SELECT name FROM skills").fetchall()
[('Python',), ('Markdown',)]
>>> database.close()
```

That adds the tables to what the database already has. If one of them exists, you get an error and nothing changes. A transaction that you started stays open, so you can still roll it back. [A database for your tests](test-database.md) shows how to use this.

## What it looked like on a date

Git has every earlier version of your files, so the database can have them too. Say that a project was removed:

``` console
$ fiche delete projects photo-sorter --yes
delete projects photo-sorter (data/projects/personal.yaml)
changed data/projects/personal.yaml
$ fiche commit
Remove photo-sorter from projects

projects:
- photo-sorter
$ fiche sqlite build/cv.db --with-history
build/cv.db: skills (2), projects (1), certifications (2), links (3), notes (1)
```

Each collection with a [key](../guides/ids.md) now has a second table, such as `projects_history`. This gives the projects as they were on March 3:

``` pycon
>>> database = sqlite3.connect("build/cv.db")
>>> query = """
...     SELECT key, data ->> 'status'
...     FROM projects_history
...     WHERE valid_from <= :date AND (valid_to > :date OR valid_to IS NULL)
...     ORDER BY key
... """
>>> database.execute(query, {"date": "2026-03-03"}).fetchall()
[('photo-sorter', 'finished'), ('recipe-site', 'active')]
>>> database.execute(query, {"date": "2026-03-31"}).fetchall()
[('recipe-site', 'active')]
>>> database.close()
```

| Column | Holds |
| --- | --- |
| `key` | The ID of the record |
| `valid_from` | When a commit made this version, such as `2026-03-02 12:00:00`, in UTC |
| `valid_to` | When the next version or the removal came. Empty for the current one. |
| `commit_id` | The commit that made this version |
| `data` | The fields that were written, as JSON |

- A date without a time means the start of that day.
- `data` is JSON because a model changes over time. An old version can have other fields than the table has columns.
- A [secret value](../guides/python.md#secret-values) is hidden here too, also in old versions.
- If the clock of someone's computer was behind, a version starts when the one before it did, so that there is no gap.
- A version of a file that can't be read is left out. The command says so, and `to_sqlite` gives a Python warning.
- A record that got a new ID ends under the old one, and starts under the new one.
- The other tables come from your files, and these from your commits. A change that you didn't commit yet is only in the first.

[History of a record](../guides/history.md) has the rules for what counts as a change, and where the history stops.

## Pitfalls

- **Changing the database.** The next run replaces it. Change the files instead.
- **Committing it.** Git can't show what changed in it. Add it to `.gitignore`.
- **Pointing the command at another database.** It refuses to replace a file that it didn't make itself.
- **Values that change on the way.** SQLite stores `NaN` as an empty value, so a required field can't hold it. If a serializer changes a value, give it a return type. Otherwise the rules of the original value apply to the new one.
