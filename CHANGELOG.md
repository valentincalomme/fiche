# Changelog

What changed in each release, for people who use fiche. The changes for the next release are in [changes](https://github.com/valentincalomme/fiche/tree/main/changes).

<!-- towncrier release notes start -->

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
