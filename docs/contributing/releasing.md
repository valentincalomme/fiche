---
example: false
---

# Release a version

**A release is a pull request that changes the version, and merging it publishes that version.** Merging any other pull request publishes nothing.

1. On a branch, run `just release 0.2.0`. It sets the version, and moves the files in `changes/` into `CHANGELOG.md`. Put the most important changes first.
2. Open a pull request called `chore: release 0.2.0`, with nothing else in it.
3. Merge it when CI is green. A version on PyPI can be hidden, but never replaced.

The `release` workflow runs every test on every system, publishes to PyPI, and then makes the tag and the GitHub release. It stops if the version already has a tag, or has no release notes.

If it fails before PyPI, the version number is still free. Merge a fix, open the [release workflow](https://github.com/valentincalomme/fiche/actions/workflows/release.yml), and press **Run workflow**. If it fails after PyPI, re-run only the failed job.

To let people try a version first, release `0.2.0rc0` in the same way. Installers skip it once there is a final version.

Before 1.0, a new middle number (0.2.0) can break things, and a new last number (0.1.1) only fixes them. From 1.0 on, only a new first number breaks things.

## How publishing is set up

PyPI trusts one workflow, `release.yml` in `valentincalomme/fiche`, with the environment `pypi`. No token is stored anywhere. If the repository or the workflow gets another name, change it in the settings on PyPI.

The `deploy-docs` workflow publishes this site to GitHub Pages. It only runs when someone starts it.

## When a new Python comes out

Add it to the classifiers in `pyproject.toml`, and run `just test tests/test_in_sync.py`. It fails for each other place that has to change.
