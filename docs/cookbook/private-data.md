# Private data

Some records shouldn't be readable by everyone who can see the repository. fiche has no encryption of its own, because [git-crypt](https://github.com/AGWA/git-crypt) already does this well: it encrypts a file when you commit it, and decrypts it on your computer. fiche then reads it like any other file. This was tested with git-crypt 0.7.0.

It's meant for a few private files. If most of the data is private, use a private repository.

## Model

``` python title="people.py"
--8<-- "tests/usage/cookbook/private-data/people.py"
```

git-crypt encrypts whole files. So private records get a file of their own, in the same collection:

``` yaml title="people/public.yaml"
--8<-- "tests/usage/cookbook/private-data/people/public.yaml"
```

## Encrypt a file

Install git-crypt, for example with `apt install git-crypt` or `brew install git-crypt`, and run this once in your repository:

``` sh
git-crypt init
```

Say which files to encrypt, **before** you make them:

``` text title=".gitattributes"
--8<-- "tests/usage/cookbook/private-data/gitattributes"
```

Then add the file:

``` yaml title="people/private.yaml"
--8<-- "tests/usage/cookbook/private-data/people/private.yaml"
```

Everything works as before. Only the commit message is different: Git doesn't encrypt it, so fiche [only counts](../guides/commits.md#encrypted-files) the records of an encrypted file.

``` console
$ fiche check --store people.py
1 collection, 2 records, no problems
$ fiche describe --store people.py
Update people: 2 added

people:
+ ann
1 added in encrypted files
```

Commit `.gitattributes` along with the data, because `fiche commit` only commits data files. Then check that the file is on this list before you push:

``` sh
git-crypt status -e
```

## Unlock it with an environment variable

Turn the key into one line of text:

``` sh
git-crypt export-key - | base64 | tr -d '\n'
```

Keep it in a password manager. Without it, nobody can read the files again. Anyone who has it in `DATA_KEY` can unlock a fresh clone:

``` sh
echo "$DATA_KEY" | base64 -d | git-crypt unlock -
```

## Unlock it in GitHub Actions

Save the same text as a [secret](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets) called `DATA_KEY`, and unlock the files before the check:

``` yaml
steps:
  - uses: actions/checkout@v7
  - uses: astral-sh/setup-uv@v7
  - run: sudo apt-get update && sudo apt-get install -y git-crypt
  - run: echo "$DATA_KEY" | base64 -d | git-crypt unlock -
    env:
      DATA_KEY: ${{ secrets.DATA_KEY }}
  - run: uv run fiche check --format github
```

GitHub doesn't give secrets to pull requests from forks, so this job fails there.

## Pitfalls

- **Forgetting to unlock.** `fiche check` then says that the file `is not UTF-8 text`. Don't save it as UTF-8, but unlock it.
- **Publishing an export.** `fiche export` and `fiche sqlite` write the readable values, except for a [`SecretStr`](../guides/python.md#secret-values). Don't put those files on a website, in the repository or in the artifacts of a workflow.
- **Encrypting a file that was committed before.** The old version stays readable in the history. Treat what it says as known, and replace passwords and keys.
- **Reviewing on GitHub.** A pull request only shows that the file changed. `git diff` shows the change on a computer where the files are unlocked.
- **Putting something private in a name.** File names, the name of the collection and your own note with `-m` are not encrypted.
- **Taking access away.** Someone who had the key can always read the versions from before. git-crypt can't replace a key either.
