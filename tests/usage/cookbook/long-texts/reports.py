from datetime import date
from typing import Annotated

from pydantic import BaseModel

from fiche import Collection, Headings, Store, slug


class Report(BaseModel, extra="forbid"):
    id: str
    title: str
    finished: date
    text: Annotated[str, Headings("# *", "## Problem", "*", "## Result")]


store = Store(
    reports=Collection(
        Report,
        "reports/*.md",
        key="id",
        generate=slug("title"),
        body="text",
        new_records="reports/{id}.md",
    )
)
