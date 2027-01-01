from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import Annotated

from fiche import Key, Record, Store
from fiche.formats import CommentFinder, Editor, Format, Found, Parser, RawRecord, Writer, register

store = Store(".")


class CardParser(Parser):
    def parse(self, text: str) -> Iterator[Found]:
        lines = [line for line in text.splitlines() if not line.startswith("#")]
        yield Found("card", None, dict(line.split(" = ") for line in lines))


class CardWriter(Writer):
    def write(self, record: RawRecord) -> str:
        return "".join(f"{name} = {value}\n" for name, value in record.items())


@dataclass
class CardEditor(Editor):
    writer: Writer

    def change(self, text: str, changed: Mapping[int, RawRecord]) -> str:
        notes = [line for line in text.splitlines(keepends=True) if line.startswith("#")]
        return "".join(notes) + self.writer.write(changed[0])


class CardComments(CommentFinder):
    def has_comments(self, text: str) -> bool:
        return text.startswith("#") or "\n#" in text


writer = CardWriter()
card = Format(
    parser=CardParser(),
    editor=CardEditor(writer),
    writer=writer,
    comments=CardComments(),
    typed=False,
)
register(".card", card)


@store.collection("cards/*.card", name="people")
class Person(Record):
    name: Annotated[str, Key()]
    city: str
