from datetime import date
from typing import Annotated

from pydantic import BaseModel

from fiche import Collection, Headings, Key, Store, slug


class Report(BaseModel, extra="forbid"):
    id: Annotated[str, Key(slug("title"))]
    title: str
    finished: date
    text: Annotated[str, Headings("# *", "## Problem", "*", "## Result")]


store = Store(
    reports=Collection(
        Report,
        "reports/*.md",
        body="text",
        new_records="reports/{id}.md",
    )
)
