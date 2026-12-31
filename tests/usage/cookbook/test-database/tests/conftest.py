import sqlite3
from contextlib import closing

import pytest
from records import store


@pytest.fixture(scope="session")
def data():
    return store.load()


@pytest.fixture
def database(data):
    with closing(sqlite3.connect(":memory:")) as database:
        data.to_sqlite(database)
        database.execute("PRAGMA foreign_keys = ON")
        yield database
