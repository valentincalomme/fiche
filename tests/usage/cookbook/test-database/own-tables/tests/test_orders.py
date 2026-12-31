from sqlmodel import select
from tables import Order


def test_finds_what_was_not_paid(session):
    orders = session.exec(select(Order).where(Order.status == "sent"))
    assert [order.cents for order in orders] == [1500, 500]
