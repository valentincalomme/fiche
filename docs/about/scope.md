---
example: false
---

# What it is not

fiche manages data that is mostly static, in files that a person can read, and edit by hand if need be. Python, a command or a web page can help with that, but the file is always enough.

- **Not a database.** Nothing runs in the background, and there are no transactions or queries on disk. The SQLite file that it can make is a copy to read from.
- **Not a website builder.** It gives your site checked data. What the page looks like is up to [Zensical or another tool](../cookbook/website.md).
- **Not a content management system.** `fiche edit` is a page on your own computer. It has no accounts, no approval steps and no place online.
- **Not a data pipeline.** It doesn't fetch on a schedule, process streams or keep two places in sync.
- **Not for data that programs write all day.** Measurements, orders and logs belong somewhere else.

## Where fiche stops

One question tells whether something fits: **could you save the data as a file in your project, open it in a text editor, and use it the same way?** That also holds for data [from somewhere else](../guides/sources.md). It only skips the copy.

The data also has to fit in memory, because fiche reads all of it each time. That gives you checks across all records, and plain Python lists to work with.

| | fiche does this | Something else does this |
| --- | --- | --- |
| **Formats** | Text that Git shows line by line, such as YAML, CSV and Markdown | Parquet, Excel and SQLite files as a source. SQLite is only something that fiche makes. |
| **Where files are** | In your project, a folder, a Git repository, or at an address | Rows of a database, or the pages of an API |
| **Logging in** | Headers for websites, and the login of Git | Signing in through a browser, renewing tokens, and storing secrets |
| **Cloud storage** | A place to plug in a connector of a few lines | A connector for each provider, with its library |
| **Size** | What fits in memory, and in a pull request | Reading in parts, indexes and queries on disk |
| **How often it changes** | Now and then, such as prices, people and posts | All the time, such as stock, orders and measurements |
| **Who changes it** | You, in your own files | The owner, in files elsewhere |
| **Fresh data** | Looks when a program runs | Runs by itself, or keeps two places in sync |

If your data is in a database or an API, let a small script save it as a CSV file, in your project or in a repository of its own. That file can then be read, compared and corrected, and fiche takes over from there. Without that step, read the database directly and check the rows with Pydantic.

## Limits

- Every command reads every file. Only files from [somewhere else](../guides/sources.md) are kept in a cache.
- Changing a record in Python doesn't change its file.
- CSV files get no help in the editor.
- An import can skip records that you already have, but not update them.
- History per record comes from Git alone, and only has what you committed. See [History of a record](../guides/history.md).
- It is young. Until version 1.0, a new middle number, such as 0.2.0, can change how something works.
