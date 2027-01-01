from fiche import Record, Store
from fiche.formats import delimited, register

store = Store(".")


register(".psv", delimited("|"))


@store.collection("books.psv", sort="title")
class Book(Record):
    title: str
    author: str
