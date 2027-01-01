# The only place where commands are written. CI and the git hooks call these too.

set windows-shell := ["powershell.exe", "-NoLogo", "-Command"]

# The oldest and newest supported version, and the one without a final release

oldest := "3.11"
newest := "3.15"
upcoming := "3.16"

# Runs in an environment of its own, and leaves .venv and uv.lock as they are

isolated := "uv run --isolated --no-default-groups --group test"
pytest_settings := "pytest -c .config/pytest.toml --rootdir ."
pytest := pytest_settings + " --cov-config .config/coverage.toml -n auto --dist worksteal"

# Without --dir, towncrier looks for the changes in .config

towncrier := "--config .config/towncrier.toml --dir ."
code := "src tests example"

# List the commands
default:
    @just --list

# Set up .venv and the git hooks
[group("setup")]
install:
    uv sync
    uv run prek install --prepare-hooks

# Upgrade uv, just, Biome, VHS and all dependencies. Needs mise.
[group("setup")]
upgrade:
    mise --env record upgrade --bump
    mise --env record lock
    uv lock --upgrade
    uv sync

# Run the linters, type checker and tests
[group("check")]
check: lint typecheck test test-page

# Run what CI runs, except for the other systems and Python versions
[group("check")]
ci: check changes docs demo build

# Run the linters, and all git hooks that check files
[group("check")]
lint:
    uv run actionlint
    uv run ast-grep scan --rule .config/ast-grep.yml {{ code }}
    biome check --error-on-warnings .
    just --fmt --check
    @# Pydantic needs exactly one version of pydantic_core, and tells people to import from it
    uv run deptry src --per-rule-ignores DEP003=pydantic_core
    uv run ruff check --no-fix {{ code }}
    uv run ruff check --no-fix --config .config/ruff.toml pyproject.toml
    uv run ruff format --check {{ code }}
    uv run rumdl check .
    uv run ryl check --config-file .config/ryl.toml .
    uv run ryl format --config-file .config/ryl.toml --check .
    uv run tombi lint --offline --error-on-warnings
    uv run tombi format --offline --check
    uv run zizmor --offline --no-progress .
    uv run prek run --all-files --skip lint --skip typecheck

# Run the type checker
[group("check")]
typecheck:
    uv run ty check --config-file .config/ty.toml

# Fix what the linter can fix, and format the code
[group("check")]
fix:
    biome check --write .
    just --fmt
    uv run ruff check --fix {{ code }}
    uv run ruff check --fix --config .config/ruff.toml pyproject.toml
    uv run ruff format {{ code }}
    uv run rumdl fmt .
    uv run ryl format --config-file .config/ryl.toml .
    uv run tombi format --offline

# Check the messages of the commits that are not on main yet
[group("check")]
check-commits base="origin/main":
    uv run cz --config .config/commitizen.toml check --rev-range {{ quote(base + "..HEAD") }}

# Check the title of a pull request, which has the same format as a commit
[group("check")]
check-title title:
    uv run cz --config .config/commitizen.toml check --message={{ quote(title) }}

# Check that a branch adds or changes an entry for the changelog, or is a release
[group("check")]
check-change base="origin/main":
    uv run towncrier check {{ towncrier }} --compare-with {{ quote(base) }}

# Check one commit message. The git hook calls this.
[private]
check-message file:
    @uv run cz --config .config/commitizen.toml check --commit-msg-file {{ quote(file) }}

# Run all tests, or some of them, such as `just test -k links`
[group("test")]
test *args:
    uv run {{ pytest }} {{ if args == "" { "--cov" } else { "" } }} {{ args }}

# Test the page of `fiche edit` in Chrome or Chromium, and that all of its script runs
[group("test")]
test-page *args:
    uv run {{ pytest_settings }} tests/page {{ args }}

# Test the page in a wheel, which is minified. What is unused was tested on the files in `src`.
[private]
test-page-of wheel:
    uv run --isolated --with {{ quote(wheel) }} {{ pytest_settings }} tests/page --deselect tests/page/test_page.py::TestEverythingIsUsed

# Run the tests on one Python version, such as 3.14
[group("test")]
test-on python *args:
    {{ isolated }} --python {{ python }} {{ pytest }} {{ args }}

# Run the tests with the lowest versions that pyproject.toml allows
[group("test")]
test-lowest *args:
    {{ isolated }} --python {{ oldest }} --resolution lowest-direct {{ pytest }} {{ args }}

# Run the tests with the newest versions that exist, instead of those in uv.lock
[group("test")]
test-highest *args:
    {{ isolated }} --python {{ newest }} --upgrade {{ pytest }} {{ args }}

# Run the tests on the upcoming Python
[group("test")]
test-upcoming *args:
    {{ isolated }} --python {{ upcoming }} --upgrade {{ pytest }} {{ args }}

# Run the tests on every supported version, and with the lowest and highest dependencies
[group("test")]
test-all: (test-on "3.11") (test-on "3.12") (test-on "3.13") (test-on "3.14") (test-on "3.15") test-lowest test-highest

# Put the real output of every command into the documentation. Name pages to limit it.
[group("docs")]
sync *pages:
    uv run tests/docs.py {{ pages }}

# Build the documentation
[group("docs")]
docs:
    @# With `python -m`, the pages can import what is in this folder
    uv run python -m zensical build --clean --strict
    @# The badge of slimify in the README reads site/badge.json, which is published with the site
    just wheel
    uv run --group release slimify badge built/*.whl --format json -o site/badge.json

# Record the terminal for the documentation, or some of it, such as `just record tidy`.
# Needs mise, which gets the rest. Run it after `just docs`, which clears the folder.
[group("docs")]
record name="*":
    ls docs/recordings/{{ name }}.tape | mise --env record exec -- xargs -I {} -P {{ num_cpus() }} uv run vhs --quiet {}

# Show the documentation while you work on it
[group("docs")]
serve-docs:
    uv run python -m zensical serve

# Find dead links in the documentation and the README, on the internet too
[group("docs")]
links: docs
    uv run lychee --config .config/lychee.toml --remap "^https://valentincalomme.github.io/fiche(/dev)? file://{{ justfile_directory() }}/site" site README.md CONTRIBUTING.md .github/SECURITY.md

# Check the data of the demo, and build its website
[group("docs")]
demo:
    uv run fiche check
    cd example && uv run --project .. python -m zensical build --clean --strict

# Build the package, slim the wheel, install it, and check how PyPI will show it
[group("release")]
build:
    just wheel
    uv build --sdist --clear
    uv run --group release slimify slim built/*.whl -o dist
    uv run --group release slimify verify built/*.whl dist/*.whl
    @# This fails if the wheel in dist was not slimmed
    uv run --group release slimify check dist/*.whl --forbid-comments all
    @# Outside of the repository, where only the wheel can give it the package
    uv run --isolated --no-project --with {{ quote(justfile_directory() / "dist") }}/*.whl --directory {{ quote(home_directory()) }} fiche --version
    uv run --group release twine check --strict dist/*
    just test-page-of dist/*.whl

# Show what makes the wheel in `dist` larger than the last release. Run `just build` first.
[group("release")]
growth:
    @uv run --group release slimify compare --package fiche dist/*.whl

# Build a wheel in `built`, with a minified page of `fiche edit`
[private]
wheel:
    @# The wheel is made from the source distribution, so this fails if a file is missing there
    uv build --sdist --clear --out-dir built
    tar -xzf built/*.tar.gz -C built
    just minify built/*/src/fiche/_page
    uv build --wheel --out-dir built built/*/

# Minify the web files in a folder. Not for `src`, where people read them.
[private]
[script("uv", "run", "--group", "release", "python")]
minify folder:
    from mimetypes import guess_type
    from pathlib import Path
    from minify import string
    for path in Path({{ quote(folder) }}).iterdir():
        text = string(guess_type(path)[0], path.read_text("utf-8"))
        path.write_text(text, "utf-8")

# Describe a change for the changelog, such as `just change added 12` for pull request 12
[group("release")]
change type pull="+":
    uv run towncrier create {{ towncrier }} {{ pull }}.{{ type }}.md

# Show what the changelog will say about the next release
[group("release")]
changes:
    uv run towncrier build {{ towncrier }} --draft --version next

# Set the version and date the changelog, such as `just release 0.1.0`. Publishes nothing.
[group("release")]
release version:
    uv run --group release bump-my-version bump --config-file .config/bumpversion.toml --current-version "$(uv run fiche --version)" --new-version {{ version }}
    uv lock
    uv run towncrier build {{ towncrier }} --yes --version "$(uv run fiche --version)"

# Print what the changelog says about a version. A final one includes its trial versions.
[group("release")]
notes version:
    @awk '/^## / { found = index($2 "rc", "{{ version }}rc") == 1; if (found && $2 != "{{ version }}") print; next } found { print; lines++ } END { exit !lines }' CHANGELOG.md
