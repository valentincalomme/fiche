# How it works, and why

## The files are the source

There is no database or index that can disagree with the files. Every command reads all of them, also those [from somewhere else](../guides/sources.md). That keeps things simple and is fast enough for hand-written data, but it's not meant for very large collections.

Exports and the SQLite database only go one way. They can be deleted and made again.

## One model for everything

The same class checks the files, sets up your editor, asks the questions in the wizard and gives Python its types. A rule is written once, in Python, and not in a separate schema language.

You register each class on a `Store` of your own. fiche doesn't look for classes by itself, so the line above a class shows that it's checked.

## Written values are yours

`check --fix` only adds and sorts. Commands that change or remove something, such as `rename` and `delete`, are separate, show what they will do, and ask first.

An ID that's in a file never changes on its own, even one that was made from the content. If a content hash followed every edit, fixing a typo would break every link to the record and hide its history.

## Text is edited, not regenerated

Most libraries that load and save a file lose something: comments, quotes, the order of fields. In a test, two libraries made to keep comments attached them to the wrong record after sorting. So `fiche` changes only the lines that need it, and moves a record as a block together with the comment above it.

As a safeguard, every new text is read back and compared before it's written. If the records differ from what was intended, nothing is written.

## Problems are reported together

A check lists everything that is wrong in every file, and not only the first mistake. Loading is all or nothing, so your code never works with half of the data.

## Git keeps the history

`fiche` doesn't store when a record was made or by whom. Git knows that, and a second copy could be wrong. `fiche log` only [reads it](../guides/history.md) and compares the records.

## Few dependencies

It needs only Pydantic and PyYAML. The only compiled code that it needs is Pydantic's own core.
