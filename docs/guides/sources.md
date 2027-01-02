---
example: false
---

# Data from somewhere else

A store reads the files in a folder. That folder doesn't have to be in your project:

| Where the files are | What you write | Can fiche change them? |
| --- | --- | --- |
| In your project | `"data"` | Yes |
| Somewhere else on this computer | `"/home/ann/shared"` or `"../shared"` | Yes |
| In another Git repository | [`Git("https://github.com/someone/blog", "data")`](other-repositories.md) | No |
| At a web address | [`File("https://example.com/rates.csv")`](#a-file-at-an-address) | No |
| At an address with another protocol, such as cloud storage | [`File(...)` with a connector](private-sources.md#write-your-own-connector) | No |
| Anywhere else | [A class of your own](#any-other-place) | No |

You can use each of them in the same three places:

- `Store(...)`, for all collections
- `store.at(...)`, for [the same collections with other files](stores.md)
- `root=` of one collection, to mix it with your own

The model, the checks and the links between records are the same for all of them.

## A file at an address

Here, the books are your own, and the tax rates of each country come from a website:

``` python title="prices.py"
--8<-- "tests/usage/guides/sources/prices.py"
```

``` yaml title="data/books.yaml"
--8<-- "tests/usage/guides/sources/data/books.yaml"
```

``` csv title="../example.com/rates.csv"
--8<-- "tests/usage/guides/sources/rates.csv"
```

``` python title="print_prices.py"
--8<-- "tests/usage/guides/sources/print_prices.py"
```

``` console
$ python print_prices.py
Emma nl 10.36
Emma be 10.07
$ fiche check --store prices.py
2 collections, 3 records, no problems
```

With `extra="ignore"`, the website can add a column without breaking your project.

`File` is a folder with one file. It takes its name from the end of the address. Some addresses don't have one, such as that of a Google spreadsheet that is published as CSV. Say what to call the file then, so that fiche knows its format:

``` python
File(
    "https://docs.google.com/spreadsheets/d/e/2PACX-1vQ/pub?output=csv",
    file="rates.csv",
)
```

## A file that needs more than an address

How to reach a file is the job of a connector. `Http` is the one for websites, and can log in:

``` python
from fiche import File, Http

File(
    "https://supplier.example.com/stock.csv",
    connector=Http(headers={"Authorization": "Bearer ${SUPPLIER_TOKEN}"}),
)
```

`${SUPPLIER_TOKEN}` is an environment variable, so the secret is never in your code. For cloud storage or another protocol, you write a connector, which is one method. [Data behind a login](private-sources.md) goes through both with a real case.

## How fresh the data is

A file at an address has no versions, and it can change or disappear at any time. You choose what that means for you:

``` python
from datetime import timedelta

File("https://example.com/rates.csv")
File("https://example.com/rates.csv", max_age=timedelta(hours=12))
File(
    "https://example.com/rates.csv",
    sha256="9d0b1f0e8c6a7b5d4e3f2a1b0c9d8e7f6a5b4c3d2e1f0a9b8c7d6e5f4a3b2c1d",
)
```

| Setting | What you read | Needs a connection |
| --- | --- | --- |
| None | The latest file | Each time |
| `max_age` | The last one that was downloaded, unless it's older than this | When it's too old |
| `sha256` | Always the same content. If the website has another one, that is an error. | The first time |

`max_age` works for [`Git`](other-repositories.md#the-latest-data-or-a-version) too, which also has real versions.

To get a `sha256`, write 64 zeros. The error then says the real one. Use it where a change that nobody looked at would be a problem. The old content is nowhere else, so if the website changes and you still need it, commit a copy to your own repository instead.

Without a connection, the latest file is an error, and not an older copy. Otherwise, nobody would notice that the data is out of date.

A program looks for the latest data once, when it first needs it. What it downloads goes in `~/.cache/fiche`, or in `%LOCALAPPDATA%\fiche` on Windows, and never in your project. You can delete that folder at any time. What wasn't used for 30 days goes by itself.

## Any other place

A connector gets one file. For a whole folder, or for a place that has real versions, extend `Remote`. It answers four questions. This one reads the newest of a few zip files, which have a date as their name:

``` python title="archive.py"
--8<-- "tests/usage/guides/sources/archive.py"
```

``` console
$ mkdir backups
$ python -m zipfile -c backups/2027-01-02.zip data/books.yaml
$ fiche check --store archive.py
1 collection, 1 record, no problems
```

| Part | What it says |
| --- | --- |
| `identity` | What tells this folder apart from all others. It is never shown. |
| `version()` | What tells the files of now apart from those of another moment |
| `name(version)` | What messages show before the name of a file. Leave passwords out. |
| `download(version, folder)` | Puts the files in an empty folder |

fiche does the rest: it keeps each version, downloads it only once, and makes sure that nothing is changed. For a folder in cloud storage, `version` can return the newest date in its list of files. Raise `RemoteError` if something goes wrong, so that commands show it as a message. To support `max_age`, add a field with that name.

## Pitfalls

- **A mistake elsewhere stops your build.** The latest data is checked like your own. A `sha256`, or a `tag` in Git, avoids that.
- **An address with a key in it.** It works, and messages leave the key out. But don't commit such an address: read it from an environment variable.
- **A page instead of a file.** `https://github.com/someone/data/blob/main/rates.csv` is a web page about the file. Use the address of its "Raw" button, or `Git`.
- **Tests that need a connection.** Point the same models to a folder with made-up files: `store.at("tests/data")`. That only works for collections without a `root` of their own, so give the remote ones a store of their own.
