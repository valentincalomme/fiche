# Puts a shell in a new project, where a recording can change anything. Each script runs it out of
# sight: `. docs/recordings/shared/project.sh FOLDER ...`. The folders are copied on top of each
# other, such as example and then the files that a page changes in it.
project="$(mktemp -d)"
for folder in "$@"; do cp -R "$folder/." "$project"; done
cd "$project" || exit
rm -rf .venv .cache site

# The same as in tests/docs.py, so that commits have the dates and hashes that the pages show
export GIT_AUTHOR_NAME=Example GIT_AUTHOR_EMAIL=example@example.com
export GIT_COMMITTER_NAME=Example GIT_COMMITTER_EMAIL=example@example.com
export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=commit.gpgSign GIT_CONFIG_VALUE_0=false
export GIT_PAGER=cat PYTHONDONTWRITEBYTECODE=1
on() { export GIT_AUTHOR_DATE="$1T12:00:00+0000" GIT_COMMITTER_DATE="$1T12:00:00+0000"; }
on 2026-03-01
git init -q -b main && git add -A && git commit -q --allow-empty -m Start

PS1='\[\e[33m\]$\[\e[0m\] '
