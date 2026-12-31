from fiche import Record, Store

store = Store("people")


@store.collection("*.yaml", name="people", key="id", sort="id")
class Person(Record):
    id: str
    name: str
    phone: str | None = None
