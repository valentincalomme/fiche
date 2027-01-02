---
example: false
---

# Data behind a login

Some files are only for you: the price list of a supplier, or a file in the cloud storage of your company. This guide reads both. It continues from [Data from somewhere else](sources.md).

Two objects share the work:

- **The source** says which data you want, and how fresh it has to be. For a single file, that is `File`.
- **The connector** says how to reach it: the protocol and the login. Many files can share one.

## A bookshop and its supplier

A bookshop keeps its own books in a file. Its supplier publishes a price list every month, on a website that needs a token. The shop wants a price list of its own, with only the books that it sells.

``` python title="shop.py"
--8<-- "tests/usage/guides/private-sources/shop.py"
```

``` yaml title="data/books.yaml"
--8<-- "tests/usage/guides/private-sources/data/books.yaml"
```

The supplier's file has more books, and a column that the shop doesn't need. `extra="ignore"` allows that:

``` csv title="../supplier.example.com/export/prices.csv"
--8<-- "tests/usage/guides/private-sources/prices.csv"
```

The prices have a store of their own, apart from the books. That makes them easy to replace in a test, as you will see below.

``` python title="price_list.py"
--8<-- "tests/usage/guides/private-sources/price_list.py"
```

With a `max_age` of a day, fiche looks for a new list at most once a day. That is plenty here. For data that changes by the minute, such as what is in stock, [fiche isn't the right tool](../start/compare.md#where-fiche-stops).

## Give it the secret

`${SUPPLIER_TOKEN}` stands for the environment variable with that name. Never write the token itself in the code, because Git keeps it forever. Without the variable, fiche says what is missing:

``` console
$ python -m fiche check --store shop.py:supplier
can't read supplier.example.com/prices.csv: the environment variable SUPPLIER_TOKEN is not set
$ SUPPLIER_TOKEN=made-up python price_list.py
{'Emma': 9.99}
```

fiche looks up the variable when it needs the file, and never shows its value. What only needs your own books works without it:

``` console
$ fiche check --store shop.py:store
1 collection, 2 records, no problems
```

On your own computer, a tool such as [direnv](https://direnv.net) or your password manager can set the variable. fiche doesn't store secrets, and doesn't read `.env` files. `uv run --env-file .env` does.

## Test without the supplier

A test should not depend on someone else's website. Give the same model a folder with made-up data. That needs no connection and no token:

``` csv title="tests/data/prices.csv"
--8<-- "tests/usage/guides/private-sources/tests/data/prices.csv"
```

``` python title="tests/test_price_list.py"
--8<-- "tests/usage/guides/private-sources/tests/test_price_list.py"
```

``` console
$ python -m pytest -q -p no:cacheprovider tests
.                                                                        [100%]
1 passed in 0.01s
```

## In CI

Save the token as a secret of the repository, and give it to the step that needs it:

``` yaml
- run: uv run fiche check --store shop.py:store --format github
- run: uv run fiche check --store shop.py:supplier --format github
  if: github.event_name != 'pull_request'
  env:
    SUPPLIER_TOKEN: ${{ secrets.SUPPLIER_TOKEN }}
```

With two steps, a mistake in the supplier's list doesn't stop a pull request that has nothing to do with it. GitHub also gives no secrets to pull requests from a fork.

## Which header

The documentation of the website says what it wants. These are common:

| The website wants | Header |
| --- | --- |
| A token | `"Authorization": "Bearer ${SUPPLIER_TOKEN}"` |
| A key | `"X-Api-Key": "${SUPPLIER_KEY}"`, often with another name |
| A name and password | `"Authorization": "Basic ${SUPPLIER_LOGIN}"`. The variable has the output of `printf 'name:password' \| base64`. |

If the website sends fiche on to another address, the headers don't go along, because that could be someone else's. Use the final address if that one needs them too.

[`Git`](other-repositories.md#private-repositories) has no connector. It uses the login that Git already has on your computer.

## Write your own connector

`Http` only knows websites. For anything else, write a connector. It has one method, which turns an address into the content of the file.

Say that the supplier moves its list to Amazon S3. Its library, boto3, knows the protocol, and finds the login that you already use for other tools:

``` python title="bucket.py"
--8<-- "tests/usage/guides/private-sources/bucket.py"
```

``` csv title="../supplier-exports/prices.csv"
--8<-- "tests/usage/guides/private-sources/bucket.csv"
```

``` console
$ fiche check --store bucket.py
1 collection, 2 records, no problems
```

The freshness, the cache, the checks and the messages stay the same. Your part is small:

- **Return the bytes of the file,** as they are. fiche picks the format by the name of the file.
- **Raise an `OSError` if it fails,** with a reason. Python already does that when there is no connection. Commands show it after the name of the file. Another kind of error shows where your code went wrong instead.
- **Leave secrets out of the error.** It can end up in the log of a CI job.
- **Make settings fields,** such as `profile` here. Look up secrets in `read`, so that importing the module works without them.

## Is this a job for fiche?

fiche reads files that a person can open and edit. A connector that builds a file out of something else, such as the pages of an API or the rows of a database, has left that behind. [Where fiche stops](../start/compare.md#where-fiche-stops) says what to do then.
