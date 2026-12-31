from pathlib import Path

from tables import CustomerBase, OrderBase

from fiche import Store

store = Store(Path(__file__).parent / "data")
store.add(CustomerBase, "customers.csv", key="id")
store.add(OrderBase, "orders.csv", key="id")
