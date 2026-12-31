from datetime import date
from typing import Annotated

from pydantic import BaseModel

from fiche import Headings, Key, Store, slug

store = Store("reports")


@store.collection("*.md", name="reports", body="text", new_records="{id}.md")
class Report(BaseModel, extra="forbid"):
    id: Annotated[str, Key(slug("title"))]
    title: str
    finished: date
    text: Annotated[str, Headings("# *", "## Problem", "*", "## Result")]
