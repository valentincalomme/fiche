---
example: false
---

# Data from another repository

A store can read its files from another Git repository, which is one of the [places where data can come from](sources.md). You don't copy them, so there is nothing to keep in sync. Use it to show posts from another blog, or to keep data and models in repositories of their own.

`Git` takes the place of a folder:

``` python title="blog.py"
--8<-- "tests/usage/guides/other-repositories/blog.py"
```

`other` has the same collections as `store`, with the files in the folder `data` of `blog-b`. Here is a post from each of the two:

``` markdown title="data/posts/pruning.md"
--8<-- "tests/usage/guides/other-repositories/data/posts/pruning.md"
```

``` markdown title="../blog-b/data/posts/typing.md"
--8<-- "tests/usage/guides/other-repositories/blog-b/typing.md"
```

Put your own posts and some of theirs in one list:

``` python title="posts.py"
--8<-- "tests/usage/guides/other-repositories/posts.py"
```

``` console
$ python posts.py
Pruning apple trees
Types for everyone
```

The other blog can read yours in the same way. That makes no circle, because each reads only the files that the other one wrote.

## The latest data, or a version

Without more settings, you get the latest data. To keep the same data until you decide otherwise, name a version, as you do for a dependency:

``` python
Git("https://github.com/someone/blog-b", "data")
Git("https://github.com/someone/blog-b", "data", branch="drafts")
Git("https://github.com/someone/blog-b", "data", tag="v1.2")
Git(
    "https://github.com/someone/blog-b",
    "data",
    rev="5bab515a52626283e70191f0c0b0934d730b35b3",
)
```

| Setting | What you read | Needs a connection |
| --- | --- | --- |
| None | The latest commit of the main branch | Each time |
| `branch` | The latest commit of another branch | Each time |
| `tag` | That tag, also if someone moves it later | The first time |
| `rev` | That commit, by its full ID | The first time |

With `max_age=timedelta(hours=1)`, fiche doesn't look for a newer commit if it did so in the last hour.

A program looks for the latest data once, when it first needs it. Start it again to look again. fiche downloads a commit only once, and only the folder that you ask for, to [a place outside of your project](sources.md#how-fresh-the-data-is).

## What is checked

``` toml title="pyproject.toml"
--8<-- "tests/usage/guides/other-repositories/pyproject.toml"
```

`fiche check` covers the other repository too. Suppose that it gets a post with a mistake:

``` markdown title="../blog-b/data/posts/compost.md"
--8<-- "tests/usage/guides/other-repositories/blog-b/compost.md"
```

``` console
$ fiche check
github.com/someone/blog-b@869c766/data/posts/compost.md: front matter: tag: Extra inputs are not permitted
1 problem found
```

The path starts with the repository and the commit that was read. Only the rules of the model count: whether files are sorted, or have their defaults written out, is up to the other repository.

!!! warning "The latest data can stop your build"

    With the latest data, a mistake in the other repository also fails your checks, your hooks and your build. Use a `tag` or a `rev` if that must not happen.

## Nothing is changed there

Commands that change data skip the other repository. With one store of your own left, you don't have to say which one you mean:

``` console
$ fiche set posts pruning title="Pruning old apple trees"
changed data/posts/pruning.md
$ fiche set posts typing title="Types" --store blog.py:other 2>&1 | tail -n 1
fiche: error: `fiche set` needs files of your own, and those of other come from somewhere else
```

## Another model

Your model doesn't have to be theirs. If you only need a few of their fields, write a model with those, in a store of its own:

``` python
theirs = Store(Git("https://github.com/someone/blog-b", "data"))


@theirs.collection("posts/*.md")
class TheirPost(Record, extra="ignore"):
    title: str
    tags: list[str] = []
```

With `extra="ignore"`, they can add fields without asking you.

## Data and models in separate repositories

The two repositories point to each other, each in its own way:

- **The data repository installs the models,** as a Python package. So its hooks and CI check every change of the data.
- **The model repository reads the data,** with `Git`. So its hooks and CI check every change of a model against the real data.

In the data repository, [uv](https://docs.astral.sh/uv/concepts/projects/dependencies/#git) can install the package from Git:

``` toml
[project]
name = "blog-data"
version = "0"
requires-python = ">=3.11"
dependencies = ["blog-models"]

[tool.uv]
package = false

[tool.uv.sources]
blog-models = { git = "https://github.com/someone/blog-models" }

[tool.fiche]
store = "data.py"
```

`data.py` then only says where the files are:

``` py
import blog_models

store = blog_models.store.at(".")
```

To make a model stricter, take three steps, so that neither repository fails in between: allow both the old and the new form, change the data, and remove the old form. [A model that changes](../cookbook/changing-model.md) has an example.

## Link to records elsewhere

[Links between collections](links.md) only find records in their own store. To link to a list that several repositories share, give that one collection a `root` of its own:

``` python title="tags.py"
--8<-- "tests/usage/guides/other-repositories/tags.py"
```

``` yaml title="../shared-lists/tags.yaml"
--8<-- "tests/usage/guides/other-repositories/tags.yaml"
```

``` yaml title="data/links.yaml"
--8<-- "tests/usage/guides/other-repositories/data/links.yaml"
```

``` console
$ fiche check --store tags.py
data/links.yaml: record 1 (line 1): tags.0: 'pyton' is not in tags, did you mean 'python'?
1 problem found
```

## Private repositories

fiche runs `git`, so it can read what you can clone. It has no setting for a password, and you should not put one in the address.

On GitHub Actions, the token of a job only reaches its own repository. Make a [fine-grained token](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-token) that can read the contents of the other one, save it as a secret, and give it to Git before the check:

``` yaml
- run: git config --global url."https://x-access-token:${TOKEN}@github.com/".insteadOf "https://github.com/"
  env:
    TOKEN: ${{ secrets.BLOG_B_TOKEN }}
- run: uv run fiche check --format github
```

## Pitfalls

- **The same ID twice.** Each store checks its own IDs. If you put records of two stores in one list, two of them can have the same ID.
- **Images in Markdown.** A post can show a picture with a relative path. fiche only reads the records, so copy such a file yourself, or use its full address.
- **Text from others on your site.** Their Markdown can hold HTML and scripts. Only read from people you trust, or clean the text before you show it.
- **The history.** `fiche log` and `--with-history` need all commits, and only the files of one are downloaded. Use them in the other repository.
- **Links in the repository.** A file that is a symbolic link is not followed.
