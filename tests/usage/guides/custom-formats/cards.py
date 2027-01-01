from collections.abc import Iterator, Mapping
from typing import Annotated

from fiche import Key, Record, Store
from fiche.formats import Format, Found, RawRecord, register

store = Store(".")


def parse(text: str) -> Iterator[Found]:
    yield Found("card", None, dict(line.split(" = ") for line in text.splitlines()))


def write(record: RawRecord) -> str:
    return "".join(f"{name} = {value}\n" for name, value in record.items())


def change(text: str, changed: Mapping[int, RawRecord]) -> str:
    return write(changed[0])


register(".card", Format(parse=parse, change=change, dump_one=write, typed=False))


@store.collection("cards/*.card", name="people")
class Person(Record):
    name: Annotated[str, Key()]
    city: str
