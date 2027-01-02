---
example: false
---

# Contribute

Everything on this page is for people who want to change fiche. You don't need it to use fiche. Read it in the [documentation of the version in development](https://valentincalomme.github.io/fiche/dev/contributing/), because that of the last release can be behind `main`.

Found a bug, or missing something? [Open an issue](https://github.com/valentincalomme/fiche/issues). Do that before you build something new too, so that you don't build what doesn't fit.

Could the bug help someone do harm? Then [report it privately](https://github.com/valentincalomme/fiche/security/policy) instead.

## Set up

You need [uv](https://docs.astral.sh/uv/), [just](https://just.systems) and [Biome](https://biomejs.dev). [mise](https://mise.jdx.dev/getting-started.html) installs all three, with the versions from `.config/mise.toml`. Python comes from uv. The tests of `fiche edit` use the Chrome or Chromium on your computer. If you have neither, run `uv run playwright install chromium`.

``` bash
mise trust && mise install   # or install uv, just and Biome yourself
just install                 # sets up .venv and the git hooks
just check                   # runs the linters, type checker and tests
```

## Commands

`just` lists every command. CI and the git hooks run the same ones, so a green `just ci` nearly always means a green pull request.

| Command | What it does |
| --- | --- |
| `just check` | Linters, types and tests |
| `just ci` | What CI runs, except for other systems and Python versions |
| `just fix` | Fixes what the linters can fix, and formats everything |
| `just test-page` | The tests of the page of `fiche edit`, in a browser |
| `just test -k links` | Some of the tests, with any options for pytest |
| `just test-on 3.14` | The tests on another version of Python |
| `just test-lowest` | The tests with the oldest dependencies that `pyproject.toml` allows |
| `just growth` | After `just build`, what makes the wheel larger than the last release |
| `just record` | Records the terminal for the documentation, see [Record the terminal](#record-the-terminal) |
| `just sync` | Puts the real output of every command into the documentation |
| `just serve-docs` | Shows the documentation while you work on it |

Each tool has its settings in `.config`, with the reasons next to them. `biome.jsonc` and `zensical.toml` are at the top, because their tools look there. `pyproject.toml` is only about the package.

## Write code

- **When a linter complains, change the code.** If the rule is wrong about a line, name the rule in a comment above that line, with the reason in a comment above that. `just lint` refuses an exception without one.
- **A parameter asks for no more than the function uses**: `Iterable` or `Mapping`, not `list` or `dict`. What a function returns is precise, so avoid `Any` there.
- **Names that another module needs have no underscore.** One underscore in the path of a module is enough, as in `fiche._formats.base`. `just lint` checks this.
- **Put things together instead of extending classes.** An object does what the objects that it holds do. Extend a class with one job, such as `Parser`, and never two at once.
- **The page of `fiche edit` follows the same rules.** Biome checks and formats its HTML, CSS and JavaScript, as Ruff does with Python. You work on the readable files, and only the wheel gets minified ones.
- **Explain a line that someone could "improve" by mistake**, in a comment.

## Add a command

1. Write an `Action` in `src/fiche/_commands`, which does the work. Make a `Command` with it, a name, a line of help and the arguments. `arguments.py` has those that several commands share, such as `DRY_RUN`.
2. Add it to `COMMANDS` in `src/fiche/__main__.py`, which is the order of `fiche --help`. Describe it on the page with all [commands](../reference/commands.md).

Raise `UsageError` if the command was called in a wrong way, and an error that extends `FicheError` for a problem that the person can solve. `main` shows both.

## Add a file format

Write a module in `src/fiche/_formats`, as in [Your own file format](../guides/custom-formats.md). fiche imports each module in that folder, and each one registers its formats, so there is no list to change. Before you start, read [which formats fit](decisions.md#only-formats-that-git-can-show-line-by-line).

Formats that look alike hold the same kinds of objects. CSV and TSV have the same parser and editor, with another `TableReader` in them. JSON and JSONC only differ in how they load a file, and JSONL is made with `lines`, as plain text is.

Then add the format to the table in [File formats](../reference/formats.md). `tests/test_formats.py` checks that you did, and tests the format together with the others.

The rest of the code never looks at the extension of a file. If it has to know something about a format, add that to `Format`, as `typed` does.

## Write tests

- The name of a test says what fiche does, so that a failure explains itself.
- Every line and branch is covered, in Python and in the script of `fiche edit`, and every style of its page is used. If a test can't reach a line, remove the line.
- Coverage says that a line ran, and not that it was right. So a test also needs the values that could break it.
- A bug gets a test that fails because of it, before the fix.

## Write documentation

The test suite follows each page, except for the posts, from top to bottom, in a new folder with a copy of `example/`. A page with `example: false` in its front matter starts with an empty folder.

| Block | What happens |
| --- | --- |
| `python title="cv.py"` | The file is written. This works for any language. Keep its text in `tests/usage`, and include it. |
| `console` | The lines that start with `$` run, and the output has to match |
| `pycon` | A Python session, also compared |
| `python` | The code has to run without errors |
| Anything else, such as `bash`, `yaml` or `text` | Only shown |

Write the `$` lines, and `just sync` fills in the output. Read the difference before you commit it: the command records what happens, and not what should happen.

Tests also check that every command, option and public name is documented, that links between pages work, that each file in `tests/usage` and each recording is shown, and that each page is in the navigation.

## Write a post

Posts are for the story behind a release, or for something that you learned. What changed goes in the [changelog](pull-requests.md#changelog-entries).

1. Write `docs/news/posts/NAME.md`, with the `date` in its front matter. Its `slug` is the end of its address, which is made from the title if you leave it out.
2. Put `<!-- more -->` after the first paragraph, which is what the list of posts shows.
3. Look at it with `just serve-docs`. Write its code in the post itself, and not in `tests/usage`, because a post doesn't change with the code.

After the merge it's on the site at once. Until a page is in a release, link to it in `dev` with its full address.

## Record the terminal

Some pages show a recording of a command. [VHS](https://github.com/charmbracelet/vhs) makes it from a script in `docs/recordings`, which types real commands and waits for what they print. If something else appears, recording fails.

1. Write `docs/recordings/NAME.tape`. Copy one that is there, and change the commands and the height. All of them share the look and the project in `docs/recordings/shared`.
2. Run `just record NAME`, and open `site/assets/recordings/NAME.gif`. The first time, mise downloads VHS, ffmpeg and the font, about 70 MB. Record after `just docs`, which empties `site`.
3. Show it on a page with `<img src="../assets/recordings/NAME.gif" alt="What happens in it">`. Zensical would report the Markdown for an image, because the file is made later. Describe it for people who can't see it, and keep the same output on the page as text, so that it can be copied, searched and tested.

The recordings are not in the repository. The `deploy-docs` workflow makes them for both versions of the site. When a pull request changes a script or the code, the `record` workflow makes a preview, which you find under "Artifacts" in its run. So you don't need VHS, which is useful on Windows, where `just record` doesn't work.
