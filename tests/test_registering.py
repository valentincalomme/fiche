import json
from pathlib import Path
from typing import Annotated

import pytest
from pydantic import BaseModel

from fiche import Collection, Key, Ref, Store
from fiche.__main__ import main

DATA = """
from typing import Annotated
from pydantic import BaseModel
from fiche import Key, Ref, Store

prod = Store("data/prod")
dev = prod.at("data/dev")

@prod.collection("projects/*.yaml", sort="name")
class Project(BaseModel):
    name: str
    skills: Annotated[list[str], Ref("skills")] = []

@prod.collection("skills.yaml")
class Skill(BaseModel):
    id: Annotated[str, Key()]
"""


@pytest.fixture
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data.py").write_text(DATA)
    (tmp_path / "pyproject.toml").write_text('[tool.fiche]\nstore = "data.py"\n')
    for name, project in (("prod", "Site"), ("dev", "Test")):
        projects = tmp_path / "data" / name / "projects"
        projects.mkdir(parents=True)
        (projects / "a.yaml").write_text(f"- {{name: {project}, skills: [python]}}\n")
        (projects.parent / "skills.yaml").write_text("- {id: python}\n")
    return tmp_path


class TestRegisteringAModel:
    def test_leaves_the_class_as_it_is(self, folder: Path) -> None:
        store = Store(folder / "data/prod")

        @store.collection("skills.yaml")
        class Skill(BaseModel):
            id: Annotated[str, Key()]

        assert Skill(id="git").id == "git"
        assert [s.id for s in store.load()[Skill]] == ["python"]

    @pytest.mark.parametrize(
        ("pattern", "name"),
        [
            ("skills.csv", "skills"),
            ("cv/skills.csv", "skills"),
            ("links/*.yaml", "links"),
            ("links/**/*.yaml", "links"),
            ("links/20*/*.yaml", "links"),
            ("links/*", "links"),
            pytest.param("side-projects.yaml", "side_projects", id="a name for templates and SQL"),
            pytest.param("*.yaml", "reading_list", id="the class if there is no name"),
        ],
    )
    def test_names_the_collection_after_its_file_or_folder(self, pattern: str, name: str) -> None:
        store = Store()

        @store.collection(pattern)
        class ReadingList(BaseModel):
            title: str

        assert list(store.collections) == [name]

    def test_asks_for_a_name_if_two_files_have_the_same(self) -> None:
        class Skill(BaseModel):
            id: str

        store = Store()
        store.add(Skill, "skills.yaml")
        with pytest.raises(TypeError, match="two collections are called 'skills', give one of"):
            store.add(Skill, "old/skills.yaml")
        store.add(Skill, "old/skills.yaml", name="old_skills")
        assert list(store.collections) == ["skills", "old_skills"]

    def test_works_from_outside_for_a_model_that_several_collections_share(self) -> None:
        class Country(BaseModel):
            code: str

        store = Store("data")
        store.add(Country, "visited.csv")
        store.add(Country, "planned.csv", key="code")
        assert store.collections["visited"].key is None
        assert store.collections["planned"].key == "code"
        with pytest.raises(TypeError, match="two collections are called 'planned'"):
            store.add(Country, "other.csv", name="planned")

    def test_reports_a_wrong_setting_at_the_class(self) -> None:
        store = Store()
        with pytest.raises(TypeError, match="Skill has no field 'title'"):

            @store.collection("skills.csv", sort="title")
            class Skill(BaseModel):
                id: str

    def test_needs_a_pydantic_model(self) -> None:
        with pytest.raises(TypeError, match="not a Pydantic model"):
            # A mistake that the types also catch
            # ty: ignore[invalid-argument-type]
            Store().add(str, "a.csv")

    def test_is_not_done_by_giving_it_to_the_store(self) -> None:
        with pytest.raises(TypeError, match="Register models on it"):
            # A mistake that the types also catch
            # ty: ignore[invalid-argument-type]
            Store(BaseModel)

    def test_can_refer_to_a_class_that_comes_later(self) -> None:
        store = Store()

        @store.collection("projects.yaml")
        class Project(BaseModel):
            skill: "Annotated[str, Ref(Skill)]"

        @store.collection("skills.yaml")
        class Skill(BaseModel):
            id: Annotated[str, Key()]

        Project.model_rebuild(_types_namespace={"Annotated": Annotated, "Ref": Ref, "Skill": Skill})
        assert list(store.collections) == ["projects", "skills"]

    def test_reports_a_link_to_nothing_once_the_store_is_used(self) -> None:
        store = Store()

        @store.collection("projects.yaml")
        class Project(BaseModel):
            skill: Annotated[str, Ref("people")]

        with pytest.raises(TypeError, match="projects refers to 'people', not in this store"):
            store.check()


class TestTheSameModelsInAnotherFolder:
    def test_includes_what_is_registered_later(self, folder: Path) -> None:
        prod = Store(folder / "data/prod")
        dev = prod.at(folder / "data/dev")

        @prod.collection("projects/*.yaml")
        class Project(BaseModel):
            name: str
            skills: list[str]

        assert [p.name for p in prod.load()[Project]] == ["Site"]
        assert [p.name for p in dev.load()[Project]] == ["Test"]

    def test_is_refused_for_collections_with_a_folder_of_their_own(self) -> None:
        class Skill(BaseModel):
            id: str

        store = Store(skills=Collection(Skill, "skills.csv"))
        with pytest.raises(TypeError, match="can't move skills:"):
            store.at("data/dev")


class TestCommandsWithSeveralStores:
    def test_check_covers_all_of_them(
        self, folder: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert main(["check"]) == 0
        (folder / "data/dev/skills.yaml").write_text("- {id: git}\n")
        assert main(["check"]) == 1
        assert "data/dev/projects/a.yaml" in capsys.readouterr().out
        assert main(["check", "--store", "data.py:prod"]) == 0

    def test_check_fix_sorts_all_of_them(self, folder: Path) -> None:
        for name in ("prod", "dev"):
            (folder / f"data/{name}/projects/a.yaml").write_text("- name: B\n- name: A\n")
        assert main(["check", "--fix"]) == 0
        for name in ("prod", "dev"):
            text = (folder / f"data/{name}/projects/a.yaml").read_text()
            assert text == "- name: A\n- name: B\n", name

    def test_the_editor_knows_the_files_of_all_of_them(self, folder: Path) -> None:
        assert main(["vscode"]) == 0
        settings = json.loads((folder / ".vscode/settings.json").read_text())
        globs = [glob for globs in settings["yaml.schemas"].values() for glob in globs]
        assert "data/prod/skills.yaml" in globs
        assert "data/dev/skills.yaml" in globs

    def test_a_command_that_changes_or_copies_data_needs_a_choice(
        self, folder: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        rename = ["rename", "skills", "python", "py", "--yes"]
        with pytest.raises(SystemExit):
            main(rename)
        message = "data.py has prod and dev, choose one with --store data.py:prod"
        assert message in capsys.readouterr().err
        assert main([*rename, "--store", "data.py:dev"]) == 0
        assert "[py]" in (folder / "data/dev/projects/a.yaml").read_text()
        assert "[python]" in (folder / "data/prod/projects/a.yaml").read_text()

    def test_the_choice_can_be_in_pyproject(self, folder: Path) -> None:
        (folder / "pyproject.toml").write_text('[tool.fiche]\nstore = "data.py:dev"\n')
        assert main(["export", "out"]) == 0
        assert json.loads((folder / "out/projects.json").read_text())[0]["name"] == "Test"

    @pytest.mark.usefixtures("folder")
    def test_an_unknown_store_is_an_error(self, capsys: pytest.CaptureFixture[str]) -> None:
        with pytest.raises(SystemExit):
            main(["check", "--store", "data.py:test"])
        assert "data.py has no Store called test" in capsys.readouterr().err

    def test_a_second_name_is_not_a_second_store(self, folder: Path) -> None:
        (folder / "data.py").write_text(DATA.replace("dev = prod.at", "same = prod\nx = str"))
        assert main(["sort"]) == 0


class TestAModelInTwoCollections:
    @pytest.fixture
    def store(self, folder: Path) -> Store:
        return Store(folder / "data/prod")

    def test_needs_the_name_of_one_of_them(self, folder: Path, store: Store) -> None:
        @store.collection("skills.yaml")
        class Skill(BaseModel):
            id: Annotated[str, Key()]

        store.add(Skill, "old.csv")
        (folder / "data/prod/old.csv").write_text("id\ncobol\n")
        data = store.load()
        assert data["old"][0] == Skill(id="cobol")
        assert data[store.collections["old"]][0] == Skill(id="cobol")
        with pytest.raises(KeyError, match="used by skills and old"):
            data[Skill]

        class Job(BaseModel):
            skill: Annotated[str, Ref(Skill)]

        store.add(Job, "jobs.yaml")
        with pytest.raises(TypeError, match="jobs refers to Skill, used by skills and old: name"):
            store.load()


class TestARecord:
    CODE = DATA.replace("(BaseModel)", "(Record)").replace("Key,", "Key, Record,")

    def test_works_like_any_other_model(self, folder: Path) -> None:
        (folder / "data.py").write_text(self.CODE)
        assert main(["check"]) == 0

    def test_rejects_a_field_that_it_does_not_have(
        self, folder: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """In a file, that is usually a typo."""
        (folder / "data.py").write_text(self.CODE)
        (folder / "data/dev/projects/a.yaml").write_text("- {name: Test, skils: [python]}\n")
        assert main(["check"]) == 1
        assert "skils: Extra inputs are not permitted" in capsys.readouterr().out
        (folder / "data.py").write_text(
            self.CODE.replace("Project(Record)", 'Project(Record, extra="ignore")')
        )
        assert main(["check"]) == 0

    def test_that_is_on_no_store_is_an_error(
        self, folder: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        (folder / "data.py").write_text(self.CODE + "\nclass Forgotten(Record): ...\n")
        with pytest.raises(SystemExit):
            main(["check"])
        assert "data.py: Forgotten is not in a Store" in capsys.readouterr().err

    def test_can_be_a_base_for_others(self, folder: Path) -> None:
        text = self.CODE.replace("Skill(Record)", "Skill(Base)")
        (folder / "data.py").write_text(
            text.replace("\n@prod", "\nclass Base(Record): ...\n\n@prod", 1)
        )
        assert main(["check"]) == 0

    def test_can_come_from_a_module_that_has_its_own_store(self, folder: Path) -> None:
        (folder / "shared.py").write_text("from fiche import Record\nclass A(Record): ...\n")
        (folder / "data.py").write_text("from shared import A\n" + self.CODE)
        assert main(["check"]) == 0
