from typing import Annotated

from fiche import Key, Record, Ref, Store, slug


class Author(Record, name="authors", files="data/authors.csv", extra="forbid"):
    id: Annotated[str, Key()]
    name: str


class Book(Record, name="books", files="data/books/*.yaml", sort="title", extra="forbid"):
    id: Annotated[str, Key(slug("title"))]
    title: str
    author: Annotated[str, Ref(Author)]


store = Store(Author, Book)
