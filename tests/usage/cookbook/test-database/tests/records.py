from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field

from fiche import Key, Record, Ref, Store

store = Store(Path(__file__).parent / "data")


@store.collection("customers.csv")
class Customer(Record):
    id: Annotated[str, Key()]
    name: str


@store.collection("orders.csv")
class Order(Record):
    id: Annotated[int, Key()]
    customer: Annotated[str, Ref(Customer)]
    status: Literal["sent", "paid"]
    cents: int = Field(ge=0)
