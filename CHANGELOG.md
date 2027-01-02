# Changelog

What changed in each release, for people who use fiche. The changes for the next release are in [changes](https://github.com/valentincalomme/fiche/tree/main/changes).

<!-- towncrier release notes start -->

## 0.3.1 (2027-01-02)

### Changed

- Show recordings of the terminal in the README and in the guides, for most commands. They show real output, which is recorded again for each release. ([#73](https://github.com/valentincalomme/fiche/pull/73))
- Replace the logo, and match the colors of the documentation to it. ([#71](https://github.com/valentincalomme/fiche/pull/71))


## 0.3.0 (2027-01-01)

### Added

- Add forms for new records, a button to delete a record, and the text of Markdown files to `fiche edit`. ([#61](https://github.com/valentincalomme/fiche/pull/61))
- Add `fiche.formats`, to teach fiche a file format of your own. A table with another separator takes one line. ([#62](https://github.com/valentincalomme/fiche/pull/62))

### Changed

- Let `fiche set` change the text of a Markdown file, by the name of its `body` field. ([#61](https://github.com/valentincalomme/fiche/pull/61))
- Read and change YAML files three to four times as fast. ([#64](https://github.com/valentincalomme/fiche/pull/64))
- Make `fiche prune` about ten times faster in large collections. ([#67](https://github.com/valentincalomme/fiche/pull/67))

### Fixed

- Fix reading a YAML file that has a tab behind a value. ([#64](https://github.com/valentincalomme/fiche/pull/64))
- Fix adding a broken link to a file that already has the same one. `fiche add`, `rename` and `delete` didn't notice it. ([#65](https://github.com/valentincalomme/fiche/pull/65))
- Fix refusing to rename or delete a record because of a broken link that was already there. ([#65](https://github.com/valentincalomme/fiche/pull/65))


## 0.2.0 (2027-01-01)

### Added

- Add `fiche edit`, which opens a page on your own computer to change records with forms. ([#52](https://github.com/valentincalomme/fiche/pull/52))
- Add `fiche set`, which changes fields of a record from the command line. ([#50](https://github.com/valentincalomme/fiche/pull/50))
- Add `fiche log`, which shows when a record was added, changed and removed, from the commits in Git. ([#47](https://github.com/valentincalomme/fiche/pull/47))
- Add `--with-history` to `fiche sqlite`, for tables with every version of each record from Git. ([#53](https://github.com/valentincalomme/fiche/pull/53))
- Add file names to `fiche check`, so that an editor can tidy a file when you save it. ([#46](https://github.com/valentincalomme/fiche/pull/46))
- Add support for an open connection to `to_sqlite`, such as a database in memory for tests. ([#49](https://github.com/valentincalomme/fiche/pull/49))
- Add the rules of your model to the SQLite database: `NOT NULL` for required fields, and `CHECK` for fixed values and limits on numbers. ([#45](https://github.com/valentincalomme/fiche/pull/45))
- Add a guide for AI agents to the package, about writing models and loading records. The end of `fiche --help` says where it is. ([#57](https://github.com/valentincalomme/fiche/pull/57))
- Add `--check` to `fiche skill`, which tells you when the instructions for agents are out of date. ([#57](https://github.com/valentincalomme/fiche/pull/57))

### Changed

- Rename the first argument of `to_sqlite` from `path` to `database`. This only breaks calls that name it, such as `to_sqlite(path="cv.db")`. ([#49](https://github.com/valentincalomme/fiche/pull/49))
- Tell you when `fiche export` and `fiche sqlite` write asterisks instead of a secret value, such as "keys: token is hidden". ([#48](https://github.com/valentincalomme/fiche/pull/48))
- Tell agents about `fiche set`, `fiche log`, `fiche commit`, encrypted files and where new records go, in the instructions from `fiche skill`. ([#57](https://github.com/valentincalomme/fiche/pull/57))

### Fixed

- Fix `fiche rename` and `fiche delete` for records in Markdown files. ([#50](https://github.com/valentincalomme/fiche/pull/50))
- Fix `fiche skill` for projects with several stores, or without a store in `pyproject.toml`. The commands in the instructions didn't work there. ([#57](https://github.com/valentincalomme/fiche/pull/57))
- Fix `fiche skill` writing through a link in `.agents` or `.claude`, which changed files in another place. It stops now. ([#59](https://github.com/valentincalomme/fiche/pull/59))

### Security

- Fix `fiche commit` and `fiche describe` showing the values of files that Git encrypts, for example with git-crypt. They only count those records now. ([#44](https://github.com/valentincalomme/fiche/pull/44))


## 0.1.0 (2026-12-31)

### Added

- Add `fiche vscode --check`, which lists the files for your editor that are out of date, so that a git hook or CI can warn you.
- Add an index to the SQLite database for each `Ref`, so that looking up what refers to a record stays fast.
- Add the line number to problems in YAML files, also for annotations on GitHub. In Python, `Problem` and `Source` have it as `line`.

### Changed

- Accept a YAML file that is empty or only has comments, as one without records.
- Print a summary after `fiche check`, such as "5 collections, 9 records, no problems".


## 0.1.0rc1 (2026-12-31)

### Added

- Add `@store.collection("skills.csv")`, which registers a Pydantic model with a file in the folder of a `Store`, and `store.add` for models from elsewhere. A collection is called after its file or folder.
- Add `store.at("data/dev")`, the same store in another folder, and `--store data.py:dev` to choose one of several.

### Changed

- Reject fields that a `Record` doesn't have. Add `extra="ignore"` to the class to allow them.

### Removed

- Remove the class arguments of `Record` that say where files are, such as `files` and `sort`. Give them to `@store.collection` above the class.


## 0.1.0rc0 (2026-12-31)

### Added

- Add fiche: describe records as Pydantic models, check the files that hold them, and keep those files tidy, linked and easy to use elsewhere.
