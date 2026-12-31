# Coding agents

An agent such as Claude Code can edit your files, but it can't tell for sure whether the result is valid. `fiche` can. There are two sets of instructions that make an agent use it: one about your data, and one about fiche itself.

## Your data

The `skill` command writes instructions for the data in your project:

``` console
$ fiche skill
.agents/skills/edit-data-files/SKILL.md
.claude/skills/edit-data-files/SKILL.md
```

Both files are the same [Agent Skill](https://agentskills.io). The first folder is shared by several tools, and Claude Code reads the second. Commit them with your project.

They tell the agent:

- Which collections there are, where their files and models are, and their rules
- To run `fiche check --fix` after every edit, and to go on until it passes
- To use `fiche rename` and `fiche delete`, so that links stay right
- To ask before a deletion that affects other records
- Not to change your models or settings to make a check pass
- Not to make up a value for a required field
- Not to copy values out of an [encrypted file](../cookbook/private-data.md)
- Which command shows [the history of a record](history.md), and which one makes [a commit](commits.md) when you ask for it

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

The commands in the instructions fit your project. With a `uv.lock`, they start with `uv run`. With [several stores](stores.md), the table lists all of them, and the agent has to say which one it changes. If you pass `--store` to `fiche skill`, the agent is told to pass it too.

Run the command again after you change your collections. It replaces only files that it wrote itself, and stops at a link to a place outside of these two folders. One of the two can link to the other. To find out in a [hook or CI job](ci.md) whether you forgot, use `--check`:

``` console
$ fiche skill --check
up to date
```

## Models and code

For writing models, or code that loads the records, fiche comes with a guide. It is installed with the package, so it describes the version that you have, while this website describes the newest one. The last line of `fiche --help` says where it is, and the instructions for your data send the agent there.

You don't have to do anything for that. To let an agent find the guide before you have any data, install it as a skill with [Library Skills](https://library-skills.io), which looks for such guides in all packages of your project:

``` sh
uvx library-skills
```

For example, you can then ask an agent to set up fiche for a list that you have.

## Don't rely on it alone

An agent can overlook instructions. A [hook or a check on GitHub](ci.md) can't be overlooked in the same way, so use one of those too. In a small trial with seven tasks, agents followed them each time. For example, they asked instead of making up a value. Seven tasks don't show how often it goes wrong.

A check proves that a value fits the model, and not that it's true. An invented date is still a valid date.
