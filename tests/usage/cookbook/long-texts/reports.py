from datetime import date
from typing import Annotated

from fiche import Headings, Key, Record, Store, slug


class Report(
    Record,
    name="reports",
    files="reports/*.md",
    body="text",
    new_records="reports/{id}.md",
    extra="forbid",
):
    id: Annotated[str, Key(slug("title"))]
    title: str
    finished: date
    text: Annotated[str, Headings("# *", "## Problem", "*", "## Result")]


store = Store(Report)
