import sqlite3

import pytest
from shop import to_pay


def test_adds_up_what_was_not_paid(database):
    assert to_pay(database, "ada") == 2000


def test_someone_without_orders_owes_nothing(database):
    assert to_pay(database, "bo") == 0


def test_an_order_needs_a_customer(database):
    with pytest.raises(sqlite3.IntegrityError):
        database.execute("INSERT INTO orders VALUES (4, 'gone', 'sent', 100)")
