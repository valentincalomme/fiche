from datetime import date

from fiche import Record, Store
from fiche.formats import RawRecord, lines, register

store = Store(".")


def read(line: str) -> dict[str, str]:
    day, _, title = line.strip().partition(" ")
    if not title:
        raise ValueError("write a date, a space and a title")
    return {"day": day, "title": title}


def write(record: RawRecord) -> str:
    return f"{record['day']} {record['title']}"


register(".log", lines(read, write, typed=False))


@store.collection("finished.log", sort="day")
class Finished(Record):
    day: date
    title: str
