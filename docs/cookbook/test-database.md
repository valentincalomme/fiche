---
example: false
---

# A database for your tests

Code that reads a database needs one with something in it before you can test it. Keep those records in files: they are easy to read, adding one is adding a line, and `fiche check` finds mistakes in them. A fixture turns them into a new database for each test.

The example is a shop, with this function to test:

``` python title="shop.py"
--8<-- "tests/usage/cookbook/test-database/shop.py"
```

## The records

Customers and their orders each have a file:

``` csv title="tests/data/customers.csv"
--8<-- "tests/usage/cookbook/test-database/tests/data/customers.csv"
```

``` csv title="tests/data/orders.csv"
--8<-- "tests/usage/cookbook/test-database/tests/data/orders.csv"
```

A model describes each of them:

``` python title="tests/records.py"
--8<-- "tests/usage/cookbook/test-database/tests/records.py"
```

``` console
$ fiche check --store tests/records.py
2 collections, 5 records, no problems
```

## You only need a database

Let fiche make the tables. The fixture reads the files once, and fills a new database in memory for each test, so tests can change what they like:

``` python title="tests/conftest.py"
--8<-- "tests/usage/cookbook/test-database/tests/conftest.py"
```

``` python title="tests/test_shop.py"
--8<-- "tests/usage/cookbook/test-database/tests/test_shop.py"
```

``` console
$ python -m pytest -q -p no:cacheprovider tests
...                                                                      [100%]
3 passed in 0.01s
```

The database follows [the rules of your models](sql.md#what-the-tables-look-like), so it also refuses an order without a customer. SQLite only checks such references after `PRAGMA foreign_keys = ON`.

Does your code open the database itself? Then write a file with `data.to_sqlite(tmp_path / "shop.db")`, and give it that path.

## You have your own tables

If your project already defines its tables, fill those instead. With [SQLModel](https://sqlmodel.tiangolo.com), put the fields in a base class. fiche checks the files with that class, and the class with `table=True` is for the database:

``` python title="tables.py"
--8<-- "tests/usage/cookbook/test-database/own-tables/tables.py"
```

``` python title="tests/records.py"
--8<-- "tests/usage/cookbook/test-database/own-tables/tests/records.py"
```

``` python title="tests/conftest.py"
--8<-- "tests/usage/cookbook/test-database/own-tables/tests/conftest.py"
```

``` python title="tests/test_orders.py"
--8<-- "tests/usage/cookbook/test-database/own-tables/tests/test_orders.py"
```

``` console
$ python -m pytest -q -p no:cacheprovider tests/test_orders.py
.                                                                        [100%]
1 passed in 0.01s
```

## Next to real data

If your project already has a store with real records, don't test with those. Use the same models with other files:

``` python
test_store = store.at("tests/data")
```

[Prod and dev data](../guides/stores.md) explains how that works.

## Pitfalls

- **Expecting another database to act the same.** SQLite is not PostgreSQL. It has other types and functions, so also run a few tests on the database that you use in production.
- **One file for every test.** When a new record breaks tests that have nothing to do with it, let those tests add their own records.
- **Copying records from production.** They can hold personal data, and Git keeps them forever. Make some up.
