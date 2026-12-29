# Every command for working on fiche. You and CI run the same recipes.

default: check

check: lint typecheck test

# Everything that CI runs.
ci: check docs demo

lint:
    uv run ruff check .
    uv run ruff format --check .

# Let ruff fix what it can.
fix:
    uv run ruff check --fix .
    uv run ruff format .

typecheck:
    uv run ty check

# Run the git hooks on every file.
hooks:
    prek run --all-files

test *args:
    uv run pytest {{ args }}

# Put the real output of every command into the docs. Name pages to limit it.
sync *pages:
    uv run tests/docs.py {{ pages }}

docs:
    uv run zensical build --clean --strict

serve-docs:
    uv run zensical serve

demo:
    uv run fiche check --store example/cv.py
    cd example && uv run --project .. python -m zensical build --clean --strict
