---
example: false
---

# Design decisions

These choices shape fiche. Read the one that touches your change before you start. Each has a status:

- **Decided** by the maintainer. Changing it needs their agreement first.
- **Working choice**, made while building. A better idea is welcome.

[How it works, and why](../about/how-it-works.md) explains the same ideas to users.

## What it is

### The files are the source

*Decided.* Everything else, such as JSON and the SQLite database, is made from the files and can be deleted. Git keeps the history, and fiche doesn't store a second copy of it. The price is that every command reads every file, so fiche is not for very large collections.

### Only formats that Git can show line by line

*Decided.* A pull request has to show what changed. This leaves out Excel files and databases as a source. fiche can import a spreadsheet that was saved as CSV.

### fiche stops where a person can't edit the file

*Decided* that the data is mostly static, fits in memory, and is in files that people can read and edit by hand. A *working choice* is the line that follows from it, which [Where fiche stops](../about/scope.md#where-fiche-stops) explains to users. Before you add a source or a connector, ask whether someone could save the same data as a file, open it in a text editor and use it the same way.

Because everything fits in memory, a connector returns the whole content, and there is no way to read a part of it or to follow changes.

So fiche has the two connections that need no new dependency, websites and Git. For others it has an interface, and no connectors for single providers: each would bring a library, and its changes would become ours. It doesn't write to other places, and has no background jobs or storage for secrets.

### Few dependencies

*Decided.* As much as possible is pure Python. Pydantic is worth its compiled core, because the model is the whole idea. PyYAML is the other one. The price is that the code that edits files is our own.

### A command is made of objects

*Working choice.* A `Command` holds an `Action` and its arguments, so the code around it stays the same for a new one. [Add a command](index.md#add-a-command) has the steps. Commands that do nearly the same hold the same kind of action, as `sort` and `populate` do. Unlike file formats, they don't register themselves, because one list gives them their order in `fiche --help`.

### File formats register themselves

*Decided.* Each format is a `Format` that is registered for an extension. So nothing else changes for a new one, and [people can add their own](../guides/custom-formats.md). A `Format` holds an object for each job, such as a parser and an editor, so what it does follows from its parts and not from its place in a hierarchy. What only some formats can do, such as holding a list, is a part that the others leave out, and two formats can share a part without being related. The price is that these parts are public: a change to them can break the formats of others.

## How data is described

### A decorator connects a model to its files

*Decided.* A model knows nothing about files. `@store.collection` registers it, as in FastAPI. In an earlier trial version, class arguments of `Record` said where the files were. Two ways to say the same thing would have been harder to learn, so those are gone. The price is that a module with models has to be imported before its collections exist.

### Models extend `Record`

*Decided.* It says that the class is about records in files. Unlike Pydantic's `BaseModel`, it rejects unknown fields, because in a file they are usually typos. It also lets fiche report a class that you forgot to register, which is a working choice. A store still takes any `BaseModel`, for models from elsewhere.

### The folder belongs to the store

*Decided.* The same models can then read prod or dev data: `store.at("data/dev")`. A store for each, with a decorator for each, was rejected, because the two could drift apart.

### A source is a folder, wherever it is

*Decided.* A folder in the project, one elsewhere on the computer, a Git repository and a web address are the same idea, so they go in the same places. The rest of the code only sees a folder with files. A *working choice* how: a `Remote` only says which version there is and how to download it, and one cache does the rest for all of them. `File` is a folder with one file, because most addresses can't list what they have. The price is that a collection still needs a pattern next to the address.

It is not called `Source`, because that is already the file and line of a record.

### A connector says how to reach a file

*Decided* that logging in and other protocols get an object of their own. A *working choice* how: `File` says which data and which version, and its `Connector` only turns an address into content. So one login serves many files, and someone who needs another protocol writes one method. `Git` has no connector, because Git already knows how to log in.

Secrets come from environment variables, which are read when the data is needed. Code that only needs your own files then works without them. A website that sends us on to another address doesn't get them there, which also means that some sites need the final address.

### Freshness is a setting

*Working choice.* Without one, a program reads the latest data, and a missing connection is an error. `max_age` accepts data that is a bit older. A `tag`, a `rev` or a `sha256` fixes it. fiche never falls back to older data by itself, because nobody would notice.

### Data from elsewhere is read, and never copied

*Decided.* `Git` reads the latest data of another repository, or a version that you name, as for a dependency. Copying the files into your own repository was rejected, because then there are two places to keep in sync. So was a lock file with a command to update it. The price is that the latest data needs a connection each time, and that a mistake there can stop your build. A tag avoids both.

### Git downloads from other repositories

*Working choice.* fiche runs `git`, so every host and every way to log in works, without a new dependency. The files of a commit go in a cache outside of the project, where they never change. Links and hooks are off, because the repository can be someone else's. The price is that Git has to be installed.

### With several stores, only checks cover all

*Working choice.* `check`, `vscode` and `skill` use every store in the file, so that nothing goes unchecked. Commands that change or copy data ask which one you mean, because a wrong guess could change prod.

### A collection only describes

*Working choice.* A `Collection` holds the settings, and users call `load` and `check` on it. Other objects do the work, and each has one job: a `Reader` reads the files, `Keys` makes missing keys and finds repeated ones, `Order` sorts, and `Defaults` knows what to write out. So the code that changes files uses the same parts, and a new rule has one place to go. The price is a few more modules to know.

## How files are changed

### A written ID never changes by itself

*Decided.* This is also true for an ID that was made from the content. Otherwise, fixing a typo would break every link to the record. `fiche rename` changes an ID everywhere at once.

### `check --fix` only sorts and adds

*Decided.* It sorts records, fills in missing IDs and writes defaults. It never deletes or changes a value that someone wrote. Commands that do are separate, and ask first. `fiche set` doesn't ask, because you typed the exact change yourself (a working choice).

### Text is edited, and not written again

*Working choice.* Libraries that keep comments put them above the wrong record after sorting, when we tried two of them. So fiche moves blocks of text, reads the result back, and writes nothing if the records differ from what was meant. The price is that some files are refused, such as YAML with anchors in the place that has to change.

### Every change is a draft first

*Working choice.* Commands that change records all fill a `Draft` with the new text of each file. It reads the files as if they were written, and refuses a problem that wasn't there before. Broken links that are already there don't block a change somewhere else, or you could only work on data without mistakes. The price is that a small change reads all data. A `Snapshot` makes sure that this happens once for each file.

### The visual editor is a local web page

*Working choice.* It works in every browser with Python's own web server. A terminal app would need a new dependency, and an extension for VS Code would be a second project in another language. The page is plain JavaScript without a framework, and only shows what the server tells it. A record is deleted after a second click, on a list of everything that goes with it. The price is that its tests need a browser, so they run apart from the others.

## What agents are told

### Instructions ship with the package

*Working choice.* A link to the website is not enough. The website describes the newest version and not the installed one, doesn't know the data of a project, and not every agent can open it. So `fiche skill` writes what is different in each project, and the guide in the package has what is the same everywhere. It is in `.agents/skills`, where [Library Skills](https://library-skills.io) looks. The guide stays short and links to the website for the rest. The price is a second text about models, so a test runs its example.

## How history is read

### The history follows the main line

*Working choice.* `fiche log` counts a merge as one change, and doesn't look at the commits of the branch. Those happened next to the others, so one after the other they would show a record going back and forth. The price is that a merge is named, and not the commit in the branch.

### Old records are not checked

*Working choice.* The model changes over time, so most old records would be reported for no reason. The price is that a field with a new name looks like one that was removed and one that was added.

## How we work

### Existing tools with settings

*Decided* for prek, ty and just, and for uv and Zensical. A tool that others maintain is better than a script of our own.

### Biome for the web files

*Working choice.* [Biome](https://biomejs.dev) checks and formats HTML, CSS and JavaScript with one program. The linters that are on PyPI don't check CSS, and the others need Node.js. The price is that Biome is not on PyPI either, so its version is in `.config/mise.toml` and not in `uv.lock`, and Dependabot doesn't update it. `just upgrade` does.

### Every example runs

*Decided.* The documentation shows files from `tests/usage`, and the tests run its commands and compare the output. The price is that a small change in a message can change many pages, which `just sync` does.

### The documentation has six parts

*Decided.* They follow the questions that people have, in this order: about (why, what it is not, how it compares), get started, guides with the cookbook, reference, contributing, and news with the changelog. A new page goes in the part whose question it answers. The price is that pages moved, and Zensical can't redirect an old address. So guides kept theirs, because every installed version links to them.

### Posts are about one day

*Working choice.* A post stays as it was written, so the tests don't run its examples. It appears on the main site right after the merge, and not with the next release. The price is that a post can only link to pages that are in the last release, or the site isn't built.

### Recordings are made when the site is published

*Decided* that the documentation shows commands in recordings of the terminal. A *working choice* how: the repository only has the scripts, so a recording always shows what the command does in that version. The price is that publishing takes a few minutes longer, and fails if a command prints something else. The `record` workflow finds that out before the merge.

### The website describes the last release

*Decided* that it does, as for [slimify](https://github.com/valentincalomme/slimify), so that people don't read about features that they can't install yet. A *working choice* how: the last release has the main address, and `main` is next to it in [`dev`](releasing.md#what-the-website-shows). Zensical has no versions of its own yet. The price is that a correction in the text waits for the next release, and that there is no menu to choose a version.

### Merging a release publishes it

*Working choice*, taken from [slimify](https://github.com/valentincalomme/slimify). Everything goes through a pull request, and there is no other button to press.

### The wheel is slimmed

*Decided.* `just build` runs [slimify](https://github.com/valentincalomme/slimify), so that people don't download what only we need. It's also a way to try out slimify on a real package. `.config/slimify.toml` says what goes: the comments, and the docstrings of private code. Public docstrings stay, because editors show them. The price is that the installed code differs from the repository, so `just build` compares what both wheels offer, and fails if anything is missing.

The summary of each CI run shows what makes the wheel larger than the last release. That doesn't fail, because growth can have a good reason. The limit in `.config/slimify.toml` does.

Slimify's action also runs in CI, and its hook checks the wheel before each push, to try out both. The action has a version of its own, so a test compares it with `uv.lock`.

### The wheel has a minified page

*Working choice.* slimify only changes Python, so `just build` minifies the files of `fiche edit` before it makes the wheel. The source distribution keeps the readable ones. The price is that people get other files than the ones in the repository, so `just build` also runs the browser tests on the wheel.
