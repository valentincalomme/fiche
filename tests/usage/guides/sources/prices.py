from fiche import Record, Store, Web

store = Store("data")


@store.collection("books.yaml")
class Book(Record):
    title: str
    price: float


@store.collection("rates.csv", root=Web("https://example.com/rates.csv"))
class Rate(Record, extra="ignore"):
    currency: str
    rate: float
