# Coding agents

An agent such as Claude Code can edit your files, but it can't tell for sure whether the result is valid. `fiche` can. The `skill` command writes instructions that make the agent use it:

``` console
$ fiche skill
.agents/skills/edit-data-files/SKILL.md
.claude/skills/edit-data-files/SKILL.md
```

Both files are the same [Agent Skill](https://agentskills.io). The first folder is shared by several tools, and Claude Code reads the second. Commit them with your project.

## What the agent is told

- Which collections there are, where their files and models are, and their rules
- To run `fiche check --fix` after every edit, and to go on until it passes
- To use `fiche rename` and `fiche delete`, so that links stay right
- To ask before a deletion that affects other records
- Not to change your models or settings to make a check pass
- Not to make up a value for a required field

``` console
$ sed -n '/## Collections/,$p' .claude/skills/edit-data-files/SKILL.md
## Collections

They are defined in `cv.py`.

| Collection | Files | Model | Rules |
| --- | --- | --- | --- |
| skills | `data/skills.yaml` | `Skill` in `cv.py` | `id` is the ID; another record must refer to each one |
| projects | `data/projects/**/*.yaml` | `Project` in `cv.py` | `id` is the ID, generated if left out |
| certifications | `data/certifications.csv` | `Certification` in `cv.py` | `id` is the ID |
| links | `data/links/**/*.yaml` | `Link` in `cv.py` | no repeated `url` |
| notes | `data/notes/*.md` | `Note` in `cv.py` | the text below the front matter is `content` |
```

Run the command again after you change your collections. It replaces only files that it wrote itself. In a project with a `uv.lock`, the instructions say `uv run fiche` instead of `fiche`.

## Don't rely on it alone

An agent can overlook instructions. A [hook or a check on GitHub](ci.md) can't be overlooked in the same way, so use one of those too. The skill hasn't been tested with an agent yet.

A check proves that a value fits the model, and not that it's true. An invented date is still a valid date.
