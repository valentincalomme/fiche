from fiche import File, Record, Store

store = Store("data")


@store.collection("books.yaml")
class Book(Record):
    title: str
    price: float


@store.collection("rates.csv", root=File("https://example.com/rates.csv"))
class Rate(Record, extra="ignore"):
    country: str
    rate: float
