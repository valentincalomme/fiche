---
example: false
---

# Release a version

**A release is a pull request that changes the version, and merging it publishes that version.** Merging any other pull request publishes nothing.

1. On a branch, run `just release 0.2.0`. It sets the version, and moves the files in `changes/` into `CHANGELOG.md`. Put the most important changes first.
2. Open a pull request called `chore: release 0.2.0`, with nothing else in it.
3. Merge it when CI is green. A version on PyPI can be hidden, but never replaced.

The `release` workflow runs every test on every system, publishes to PyPI, makes the tag and the GitHub release, and then publishes [the documentation of that version](#what-the-website-shows). It stops if the version already has a tag, or has no release notes.

If it fails before PyPI, the version number is still free. Merge a fix, open the [release workflow](https://github.com/valentincalomme/fiche/actions/workflows/release.yml), and press **Run workflow**. If it fails after PyPI, re-run only the failed job.

To let people try a version first, release `0.2.0rc0` in the same way. Installers skip it once there is a final version.

Before 1.0, a new middle number (0.2.0) can break things, and a new last number (0.1.1) only fixes them. From 1.0 on, only a new first number breaks things.

## How publishing is set up

PyPI trusts one workflow, `release.yml` in `valentincalomme/fiche`, with the environment `pypi`. No token is stored anywhere. If the repository or the workflow gets another name, change it in the settings on PyPI.

## What the website shows

The site has the documentation of two versions:

| Address | Version |
| --- | --- |
| [`/fiche/`](https://valentincalomme.github.io/fiche/) | The last release, without trial versions |
| [`/fiche/dev/`](https://valentincalomme.github.io/fiche/dev/) | `main`, with a banner that says so |

The `deploy-docs` workflow builds both, after every merge and after each release. So a change shows up in `dev` at once, and at the main address when it is released. That also goes for a correction in the text, but not for [posts](index.md#write-a-post), which don't wait. If one can't wait, release a new version.

A page that is new on `main` already has its later address too, with the same banner. This way, a link to it works before the release. No page of the last release links to it.

Link to the main address, except in texts for contributors, such as `CONTRIBUTING.md`. They describe `main`, so they need `dev`.

To see the banner, run `MIKE_DOCS_VERSION=dev just docs` and open `site/index.html`. The banner is in `.config/theme/main.html`. A pull request that changes the workflow also builds the whole site, which you find under "Artifacts" in its run.

## When a new Python comes out

Add it to the classifiers in `pyproject.toml`, and run `just test tests/test_in_sync.py`. It fails for each other place that has to change.
