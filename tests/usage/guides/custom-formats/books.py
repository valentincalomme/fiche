from fiche import Record, Store
from fiche.formats import Delimited, register

store = Store(".")


@register(".psv")
class Pipes(Delimited):
    delimiter = "|"


@store.collection("books.psv", sort="title")
class Book(Record):
    title: str
    author: str
