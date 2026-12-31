import random
from datetime import date
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
import yaml
from pydantic import BaseModel, Field

from fiche import Collection, CollectionError, content_hash, slug, uuid
from fiche._fix import FixError, plan, write


class Item(BaseModel, extra="forbid"):
    id: str
    title: str
    tags: list[str] = []
    note: str | None = None
    status: str = "new"


ALL = {"keys", "sort", "defaults"}


def fixed(path: Path, text: str, what: set[str] = ALL, model: Any = Item, **settings: Any) -> str:
    """Write a file, fix it, check that nothing is left to fix, and return its text."""
    path.write_bytes(text.encode())
    collection = Collection(model, path.name, root=path.parent, **settings)
    write(plan({"items": collection}, what))
    assert plan({"items": collection}, what) == []
    if what == ALL:
        assert collection.check() == []
    return path.read_bytes().decode()


YAML = """\
# My items

# About zeta
- id: zeta
  title: 'Zeta'   # quoted
  tags: [a,   b]

# About alpha
- id: alpha
  title: Alpha  # inline
  note: |
    # not a comment

    text

# The end
"""


def test_sort_yaml_keeps_comments_and_spacing(tmp_path: Path) -> None:
    assert (
        fixed(tmp_path / "a.yaml", YAML, key="id", sort="id")
        == """\
# My items

# About alpha
- id: alpha
  title: Alpha  # inline
  note: |
    # not a comment

    text

# About zeta
- id: zeta
  title: 'Zeta'   # quoted
  tags: [a,   b]

# The end
"""
    )


def test_populate_yaml_adds_lines_and_nothing_else(tmp_path: Path) -> None:
    result = fixed(tmp_path / "a.yaml", YAML, {"populate"}, key="id")
    added = [line for line in result.splitlines() if line not in YAML.splitlines()]
    assert added == ["  note: null", "  status: new", "  tags: []", "  status: new"]
    kept = [line for line in result.splitlines() if line not in added]
    assert kept == YAML.splitlines()


@pytest.mark.parametrize(
    ("name", "before", "after"),
    [
        (
            "a.yaml",
            "- title: Été 1  # c\n- {title: Two}\n- id: two\n  title: X",
            '- id: ete-1\n  title: Été 1  # c\n- {id: "two-2", title: Two}\n- id: two\n  title: X',
        ),
        ("a.yaml", "# one\ntitle: One\n", "# one\nid: one\ntitle: One\n"),
        (
            "a.json",
            '[\n  {\n    "title": "É"\n  }\n]\n',
            '[\n  {\n    "id": "e",\n    "title": "É"\n  }\n]\n',
        ),
        (
            "a.jsonl",
            '{"title":"A"}\n{"id":"b","title":"B"}\n',
            '{"id": "a", "title": "A"}\n{"id":"b","title":"B"}\n',
        ),
        ("a.csv", 'title,note\n"A, b",x\n', 'id,title,note\na-b,"A, b",x\n'),
        ("a.tsv", "title\nA, b\n", "id\ttitle\na-b\tA, b\n"),
        ("a.csv", 'id,title\n,A\n"b","B"\n', 'id,title\na,A\n"b","B"\n'),
        ("a.toml", '# top\ntitle = "A"  # t\n', '# top\nid = "a"\ntitle = "A"  # t\n'),
        (
            "a.md",
            "---\ntitle: A  # t\n---\n\n# Body\n---\nend",
            "---\nid: a\ntitle: A  # t\n---\n\n# Body\n---\nend",
        ),
    ],
)
def test_generated_ids(tmp_path: Path, name: str, before: str, after: str) -> None:
    assert fixed(tmp_path / name, before, key="id", generate=slug("title")) == after


def test_toml_list(tmp_path: Path) -> None:
    text = """\
# head

# About b
[[item]]
title = "B" # inline

# About a
[[item]]
title = "A"

[other]
x = 1
"""
    result = fixed(
        tmp_path / "a.toml", text, at="item", key="id", generate=slug("title"), sort="id"
    )
    assert (
        result
        == """\
# head

# About a
[[item]]
id = "a"
title = "A"

# About b
[[item]]
id = "b"
title = "B" # inline

[other]
x = 1
"""
    )


def test_yaml_records_under_an_entry(tmp_path: Path) -> None:
    text = "items:\n  - id: b\n    title: B\n  # a\n  - id: a\n    title: A\n# next\nother: 1\n"
    assert fixed(tmp_path / "a.yaml", text, at="items", key="id", sort="id") == (
        "items:\n  # a\n  - id: a\n    title: A\n  - id: b\n    title: B\n# next\nother: 1\n"
    )


def test_windows_files_stay_windows_files(tmp_path: Path) -> None:
    text = "\ufeffid,title\r\nb,B\r\na,A\r\n"
    assert fixed(tmp_path / "a.csv", text, sort="id") == "\ufeffid,title\r\na,A\r\nb,B\r\n"


def test_sorting_order(tmp_path: Path) -> None:
    text = "id,title,note\n1,b,\n2,B,2\n3,a,1\n4,b,3\n"
    result = fixed(tmp_path / "a.csv", text, sort=["title", "-note"])
    assert [line[0] for line in result.splitlines()[1:]] == ["3", "2", "4", "1"]


def test_content_hash_is_kept_when_the_content_changes(tmp_path: Path) -> None:
    settings: dict[str, Any] = {"key": "id", "generate": content_hash("title")}
    first = fixed(tmp_path / "a.yaml", "title: One\n", **settings)
    assert fixed(tmp_path / "b.yaml", "title: One\n", **settings) == first
    edited = first.replace("One", "Two")
    assert fixed(tmp_path / "a.yaml", edited, **settings) == edited


def test_equal_hashes_are_duplicates(tmp_path: Path) -> None:
    (tmp_path / "a.csv").write_text("title\nA\nA\n")
    items = Collection(Item, "a.csv", root=tmp_path, key="id", generate=content_hash("title"))
    assert [p.fixable for p in items.check()] == [True, True, False]


def test_missing_ids_stop_loading_but_untidy_files_do_not(tmp_path: Path) -> None:
    (tmp_path / "a.csv").write_text("id,title\nb,B\na,A\n")
    items = Collection(Item, "a.csv", root=tmp_path, key="id", sort="id", populate_defaults=True)
    assert all(p.fixable for p in items.check())
    assert len(items.load()) == 2
    (tmp_path / "a.csv").write_text("title\nB\n")
    items = Collection(Item, "a.csv", root=tmp_path, key="id", generate=uuid())
    with pytest.raises(CollectionError, match="missing"):
        items.load()


def test_id_that_can_not_be_made(tmp_path: Path) -> None:
    (tmp_path / "a.yaml").write_text("- tags: []\n")
    items = Collection(Item, "a.yaml", root=tmp_path, key="id", generate=slug("title"))
    assert "can't be made without title" in str(items.check()[-1])
    assert plan({"items": items}, ALL) == []


class Visit(BaseModel):
    title: str
    day: date = Field(default_factory=date.today)
    ref: str = Field(default_factory=lambda: uuid4().hex)
    tags: list[str] = Field(default_factory=list)
    status: str = "new"


def test_only_changing_defaults_are_written_unless_asked(tmp_path: Path) -> None:
    for name, text in (("a.yaml", "- title: A\n"), ("a.toml", 'title = "A"\n')):
        result = fixed(tmp_path / name, text, model=Visit)
        assert "day" in result
        assert "ref" in result
        assert "tags" not in result
        assert "status" not in result
        record = Collection(Visit, name, root=tmp_path).load()[0]
        assert record == Collection(Visit, name, root=tmp_path).load()[0]


@pytest.mark.parametrize(
    ("name", "text", "settings"),
    [
        ("a.yaml", "[{id: b, title: B}, {id: a, title: A}]", {"sort": "id"}),
        ("a.yaml", "- &x {id: b, title: B}\n- <<: *x\n  id: a\n", {"sort": "id"}),
        (
            "a.toml",
            'item = [{id = "b", title = "B"}, {id = "a", title = "A"}]',
            {"sort": "id", "at": "item"},
        ),
        ("a.jsonc", '[{"id": "b", "title": "B"}, {"id": "a", "title": "A"}] // x', {"sort": "id"}),
        ("a.csv", "id,title\na,A\n", {"populate_defaults": True}),
    ],
)
def test_files_that_can_not_be_fixed_are_left_alone(
    tmp_path: Path, name: str, text: str, settings: dict[str, Any]
) -> None:
    (tmp_path / name).write_text(text)
    items = Collection(Item, name, root=tmp_path, **settings)
    if name == "a.csv":  # a list doesn't fit in a cell
        with pytest.raises(FixError, match="cell"):
            plan({"items": items}, {"populate"})
    else:
        with pytest.raises(FixError):
            plan({"items": items}, ALL)
    assert (tmp_path / name).read_text() == text


def test_markdown_body(tmp_path: Path) -> None:
    class Post(BaseModel, extra="forbid"):
        title: str
        draft: bool = False
        content: str

    text = "---\ntitle: Hi\n---\n# Hi\n\n---\nid: not a field\n"
    result = fixed(tmp_path / "a.md", text, model=Post, body="content", populate_defaults=True)
    assert result == text.replace("title: Hi\n", "title: Hi\ndraft: false\n")
    (post,) = Collection(Post, "a.md", root=tmp_path, body="content").load()
    assert post.content == "# Hi\n\n---\nid: not a field\n"

    (tmp_path / "b.md").write_text("# No fields\n")
    assert "title: Field required" in str(Collection(Post, "b.md", root=tmp_path).check()[0])


def test_random_yaml_styles(tmp_path: Path) -> None:
    """Whatever the style, a fix either gives the right records or changes nothing."""
    rng = random.Random(4)
    changed = 0
    for number in range(400):
        lines = rng.choice([[], ["# file"], ["# file", ""], ["---"]])[:]
        indent = " " * rng.choice([0, 0, 2])
        names = rng.sample("abcdefgh", rng.randint(1, 5))
        for name in names:
            if rng.random() < 0.4:
                lines.append(f"{indent}# about {name}")
            fields = [f"title: {rng.choice([name, repr(name), f'{name}  # c'])}"]
            if rng.random() < 0.5:
                fields.append(f"id: {name}")
            fields += rng.choice(
                [
                    [],
                    ["tags: [x, y]"],
                    ["tags:", "- x", "- 'y'  # c"],
                    ["tags:", "  - x", "", "  - y"],
                    ["note: |", "  # text", "", "  more"],
                    ["note: >-", "  a", "  b", ""],
                    ["note: plain", "  goes on"],
                    ["note:"],
                    ["status: 'it''s'"],
                ]
            )
            if rng.random() < 0.15:
                lines.append(f"{indent}- {{title: {name}, tags: [q]}}")
            else:
                gap = rng.choice([" ", "   "])
                lines.append(f"{indent}-{gap}{fields[0]}")
                lines += [f"{indent} {gap}{f}" if f else "" for f in fields[1:]]
            lines += [""] * rng.choice([0, 0, 1, 2])
        text = "\n".join(lines) + rng.choice(["", "\n"])
        if text.endswith(("more", "  b")):
            text += "\n"  # without it, the text itself would change when moved
        path = tmp_path / f"{number}.yaml"
        path.write_text(text)
        before = yaml.safe_load(text)
        settings: dict[str, Any] = {"key": "id", "generate": slug("title"), "sort": "title"}
        settings["populate_defaults"] = rng.random() < 0.5
        result = fixed(path, text, **settings)
        after = yaml.safe_load(result)
        assert [r["title"] for r in after] == sorted(names)
        for old in before:
            new = next(r for r in after if r["title"] == old["title"])
            assert old.items() <= new.items()
            assert new["id"] == new["title"]
        comments = sorted(line.strip() for line in text.splitlines() if "# about" in line)
        assert comments == sorted(li.strip() for li in result.splitlines() if "# about" in li)
        for i, line in enumerate(result.splitlines()):
            if "# about" in line:
                below = "\n".join(result.splitlines()[i + 1 : i + 3]).replace("'", "")
                assert f"title: {line.strip()[-1]}" in below
        changed += result != text
    assert changed > 300


def test_an_invalid_record_does_not_stop_the_others(tmp_path: Path) -> None:
    path = tmp_path / "a.yaml"
    path.write_text("- id: 1\n- title: Two\n")
    items = Collection(Item, "a.yaml", root=tmp_path, key="id", generate=slug("title"))
    write(plan({"items": items}, ALL))
    assert path.read_text() == "- id: 1\n- id: two\n  title: Two\n"


def test_a_text_that_would_lose_a_record_is_not_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No way to cause this is known, so this breaks the function that makes the text."""
    (tmp_path / "a.yaml").write_text("- {id: b, title: B}\n- {id: a, title: A}\n")
    monkeypatch.setattr("fiche._fix.rewrite", lambda *_: "- {id: a, title: A}\n")
    items = Collection(Item, "a.yaml", root=tmp_path, key="id", sort="id")
    with pytest.raises(FixError, match="without changing its data"):
        plan({"items": items}, ALL)
