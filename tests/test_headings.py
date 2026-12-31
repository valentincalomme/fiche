from pathlib import Path
from typing import Annotated, Any

import pytest
from pydantic import BaseModel, TypeAdapter

from fiche import Collection, Headings
from fiche._headings import find_headings


def test_finding_headings() -> None:
    text = """\
# Title #
Intro
## Two words  ##
```python
# code
```
~~~~
## code
~~~
# still code
~~~~
<!-- # comment
## comment -->
Under
=====
Also under
---
- item
---
| a |
---
#hashtag
    # indented code
#### C# and F#
##
"""
    assert list(find_headings(text)) == [
        "# Title",
        "## Two words",
        "# Under",
        "## Also under",
        "#### C# and F#",
        "##",
    ]


@pytest.mark.parametrize(
    ("headings", "problem"),
    [
        (["# A", "## Goal", "## Result"], None),
        (["# A", "## Goal", "### x", "## y", "## Result"], None),
        (["# A", "## Goal", "## Result", "## Result"], None),
        (["## Goal"], "found '## Goal' where '# *' should be"),
        (["# A", "## Goals"], "found '## Goals' where '## Goal' should be"),
        (["# A", "## Goal", "## x"], "'## Result' is missing"),
        ([], "'# *' is missing"),
    ],
)
def test_rule(headings: list[str], problem: str | None) -> None:
    rule = Headings("# *", "## Goal", "*", "## Result")
    assert rule.problem("\n\n".join(headings)) == problem


def test_nothing_after_the_last_heading() -> None:
    assert Headings("# A").problem("# A\n## B") == "found '## B' where the end should be"
    with pytest.raises(ValueError, match="Goal"):
        Headings("Goal")


def test_in_a_collection(tmp_path: Path) -> None:
    class Page(BaseModel):
        title: str
        content: Annotated[str, Headings("## Goal")]

    (tmp_path / "a.md").write_text("---\ntitle: A\n---\n## Gaol\n")
    (problem,) = Collection(Page, "*.md", root=tmp_path, body="content").check()
    assert problem.message == "content: found '## Gaol' where '## Goal' should be"
    assert Page.model_json_schema()["properties"]["content"]["type"] == "string"


def test_a_text_that_may_be_missing() -> None:
    kind: Any = Annotated[str | None, Headings("# Why")]
    assert TypeAdapter(kind).validate_python(None) is None
