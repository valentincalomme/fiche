"""What `fiche add` asks, and how it goes on after an answer that doesn't fit."""

import enum
import sys
from pathlib import Path
from typing import Annotated, Any, Literal

import pytest
from pydantic import BaseModel, Field, model_validator

from answers import answer
from fiche import Headings, Key, Ref, Store
from fiche._move import MoveError
from fiche._wizard import add, read_fields


class Level(enum.Enum):
    LOW = "low"
    HIGH = "high"


def ask(store: Store) -> dict[str, Any]:
    """Go through the questions for a new record, and return what would be written."""
    ((_, record),) = add(store, "items", {}, None, ask=True).added
    return record


class TestQuestions:
    def test_a_field_can_explain_itself(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        store = Store(tmp_path)

        @store.collection("items.yaml", name="items")
        class Item(BaseModel):
            title: str = Field(description="Shown on the page.")

        answer(monkeypatch, "One")
        assert ask(store) == {"title": "One"}
        assert "Shown on the page." in capsys.readouterr().out

    def test_choices_have_numbers(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        store = Store(tmp_path)

        @store.collection("items.yaml", name="items")
        class Item(BaseModel):
            level: Level
            size: Annotated[Literal["s", "m"], Field()] | None = None
            code: int | str = 0

        answer(monkeypatch, "2", "1", "")
        assert ask(store) == {"level": "high", "size": "s"}
        assert "1) low  2) high" in capsys.readouterr().out

    def test_many_choices_are_only_counted(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        store = Store(tmp_path)

        @store.collection("skills.yaml", name="skills")
        class Skill(BaseModel):
            id: Annotated[str, Key()]

        @store.collection("items.yaml", name="items")
        class Item(BaseModel):
            skill: Annotated[str, Ref(Skill)]

        (tmp_path / "skills.yaml").write_text("".join(f"- id: s{i}\n" for i in range(30)))
        answer(monkeypatch, "s7")
        assert ask(store) == {"skill": "s7"}
        assert "One of the 30 keys of skills" in capsys.readouterr().out

    def test_a_link_to_a_collection_without_files_can_stay_empty(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        store = Store(tmp_path)

        @store.collection("skills.yaml", name="skills")
        class Skill(BaseModel):
            id: Annotated[str, Key()]

        @store.collection("items.yaml", name="items")
        class Item(BaseModel):
            skill: Annotated[str, Ref(Skill)] | None = None

        answer(monkeypatch, "")
        assert ask(store) == {}

    def test_an_answer_that_yaml_can_not_read_is_a_text(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        store = Store(tmp_path)

        @store.collection("items.yaml", name="items")
        class Item(BaseModel):
            stars: int

        answer(monkeypatch, "[3", "3")
        assert ask(store) == {"stars": 3}
        assert "should be a valid integer" in capsys.readouterr().out

    def test_problems_with_the_whole_record_start_it_again(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        store = Store(tmp_path)

        @store.collection("items.yaml", name="items")
        class Item(BaseModel):
            start: int
            end: int

            @model_validator(mode="after")
            def _in_order(self) -> "Item":
                if self.start > self.end:
                    raise ValueError("it ends before it starts")
                return self

        left = answer(monkeypatch, "3", "1", "", "4")
        assert ask(store) == {"start": 3, "end": 4}
        assert not left
        assert "it ends before it starts" in capsys.readouterr().out


class TestFiles:
    @pytest.fixture
    def item(self, tmp_path: Path) -> Store:
        store = Store(tmp_path)

        @store.collection("*.yaml", name="items")
        class Item(BaseModel):
            title: str

        return store

    def test_the_only_file_needs_no_question(
        self, item: Store, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        (tmp_path / "a.yaml").write_text("- title: One\n")
        answer(monkeypatch, "Two")
        assert ask(item) == {"title": "Two"}

    def test_several_files_have_numbers(
        self,
        item: Store,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        for name in ("a", "b"):
            (tmp_path / f"{name}.yaml").write_text(f"- title: {name}\n")
        answer(monkeypatch, "2", "Two")
        addition = add(item, "items", {}, None, ask=True)
        assert [change.path.name for change in addition.changes] == ["b.yaml"]
        assert "1) a.yaml  2) b.yaml" in capsys.readouterr().out


class TestEditor:
    @pytest.fixture
    def note(self, tmp_path: Path) -> Store:
        store = Store(tmp_path)

        @store.collection("*.md", name="items", body="text")
        class Item(BaseModel):
            title: Annotated[str, Key()]
            text: Annotated[str, Headings("# Why")]

        return store

    def test_opens_again_until_the_text_fits(
        self,
        note: Store,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        # The first time it ruins the heading, and the second time it repairs it.
        script = tmp_path / "edit.py"
        script.write_text(
            "import sys, pathlib\n"
            "p = pathlib.Path(sys.argv[1]); t = p.read_text()\n"
            "p.write_text('# Who' if '# Why' in t else '# Why')\n"
        )
        monkeypatch.setenv("VISUAL", f"{sys.executable} {script}")
        answer(monkeypatch, "a.md", "A", "", "")
        assert ask(note)["text"] == "# Why"
        assert "'# Why'" in capsys.readouterr().out

    def test_starts_from_the_earlier_text_after_a_duplicate(
        self, note: Store, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        (tmp_path / "old.md").write_text("---\ntitle: A\n---\n# Why\n")
        script = tmp_path / "edit.py"
        script.write_text(
            "import sys, pathlib\n"
            "p = pathlib.Path(sys.argv[1]); p.write_text(p.read_text() + 'more\\n')\n"
        )
        monkeypatch.setenv("VISUAL", f"{sys.executable} {script}")
        answer(monkeypatch, "new.md", "A", "", "B", "")
        assert ask(note) == {"title": "B", "text": "# Why\nmore\nmore\n"}

    def test_that_fails_is_named(self, note: Store, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("VISUAL", "no-such-editor")
        answer(monkeypatch, "a.md", "A", "")
        with pytest.raises(MoveError, match="the editor 'no-such-editor' failed"):
            ask(note)


@pytest.mark.parametrize(
    ("argument", "message"),
    [("stars", "should look like field=value"), ("stars=many", "stars: Input should be")],
)
def test_arguments_that_do_not_fit(tmp_path: Path, argument: str, message: str) -> None:
    store = Store(tmp_path)

    @store.collection("items.yaml", name="items")
    class Item(BaseModel):
        stars: int

    with pytest.raises(MoveError, match=message):
        read_fields(store, "items", [argument])
