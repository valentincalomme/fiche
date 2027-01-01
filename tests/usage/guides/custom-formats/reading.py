from datetime import date

from fiche import Record, Store
from fiche.formats import Lines, RawRecord, register

store = Store(".")


@register(".log")
class ReadingLog(Lines):
    typed = False

    def read_line(self, line: str) -> dict[str, str]:
        day, _, title = line.strip().partition(" ")
        if not title:
            raise ValueError("write a date, a space and a title")
        return {"day": day, "title": title}

    def write_line(self, record: RawRecord) -> str:
        return f"{record['day']} {record['title']}\n"


@store.collection("finished.log", sort="day")
class Finished(Record):
    day: date
    title: str
