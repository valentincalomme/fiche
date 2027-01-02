from datetime import timedelta
from typing import Annotated

from pydantic import Field

from fiche import File, Http, Key, Record, Store

login = Http(headers={"Authorization": "Bearer ${SUPPLIER_TOKEN}"})

store = Store("data")
supplier = Store(
    File(
        "https://supplier.example.com/export/prices.csv",
        connector=login,
        max_age=timedelta(days=1),
    )
)


@store.collection("books.yaml")
class Book(Record):
    isbn: Annotated[str, Key()]
    title: str


@supplier.collection("prices.csv")
class Price(Record, extra="ignore"):
    isbn: Annotated[str, Key()]
    price: Annotated[float, Field(gt=0)]
