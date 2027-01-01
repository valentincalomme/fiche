"""What the page of `fiche edit` can ask, and which requests are refused."""

import json
import threading
from collections.abc import Generator
from datetime import date
from decimal import Decimal
from http.client import HTTPConnection
from pathlib import Path
from typing import Annotated, Any, Literal

import pytest
from pydantic import Field, SecretStr

from fiche import Headings, Key, Record, Ref, Store, slug
from fiche.__main__ import main
from fiche._server import EditServer

PROJECTS = """\
- id: site # short
  name: Site
  status: active # for now
  started: 2026-02-01
  skills: [python]
- id: tool
  name: Tool
  status: finished
  started: 2025-01-01
  public: true
  stars: 5
  tags: ["a, b", c]
  client: {city: Ghent}
"""


class Browser:
    """Sends requests as the page does, unless a test says otherwise."""

    def __init__(self, server: EditServer) -> None:
        """Pretend to have the page of this server open."""
        self.port = server.port
        self.headers = {"Origin": f"http://127.0.0.1:{self.port}"}

    def send(self, method: str, path: str, body: Any = None, **headers: str | None) -> Any:
        """The status and the answer."""
        connection = HTTPConnection("127.0.0.1", self.port, timeout=10)
        # A browser sends no body with GET. The server wouldn't read it, and on Windows the
        # connection can then break before the answer arrives.
        text = body if body is None or isinstance(body, str) else json.dumps(body)
        sent = {k: v for k, v in {**self.headers, **headers}.items() if v is not None}
        connection.request(method, path, text, sent)
        response = connection.getresponse()
        answer = response.read().decode()
        connection.close()
        is_json = "json" in (response.headers["Content-Type"] or "")
        return response.status, json.loads(answer) if is_json else answer

    def show(self, collection: str = "projects") -> Any:
        status, answer = self.send("GET", f"/collections/{collection}")
        assert status == 200, answer
        return answer

    def save(self, key: str, values: Any, before: Any, collection: str = "projects") -> Any:
        asked = {"collection": collection, "key": key, "values": values, "before": before}
        return self.send("POST", "/set", asked)

    def add(self, values: Any, collection: str = "projects", file: str | None = None) -> Any:
        return self.send("POST", "/add", {"collection": collection, "values": values, "file": file})

    def delete(
        self, key: str, collection: str = "projects", agreed: Any = None, before: Any = None
    ) -> Any:
        asked = {"collection": collection, "key": key, "before": before or {}, "agreed": agreed}
        return self.send("POST", "/delete", asked)


@pytest.fixture
def store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Store:
    monkeypatch.chdir(tmp_path)
    store = Store(tmp_path)

    @store.collection("skills.yaml")
    class Skill(Record):
        id: Annotated[str, Key()]

    @store.collection("projects.yaml")
    class Project(Record):
        id: Annotated[str, Key(slug("name"))]
        name: str = Field(description="Shown on the page.")
        status: Literal["active", "finished"]
        started: date
        skills: Annotated[list[str], Ref(Skill)] = Field(default=[])
        public: bool = False
        stars: int = 3
        tags: list[str] = Field(default=[])
        client: dict[str, str] | None = None
        about: int | str = ""

    @store.collection("notes/*.md", body="content")
    class Note(Record):
        content: str

    (tmp_path / "skills.yaml").write_text("- id: python\n- id: git\n")
    (tmp_path / "projects.yaml").write_text(PROJECTS)
    (tmp_path / "notes").mkdir()
    (tmp_path / "notes" / "a.md").write_text("Hello\n")
    return store


@pytest.fixture
def browser(store: Store) -> Generator[Browser]:
    with EditServer(store) as server:
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
        thread.start()
        yield Browser(server)
        server.shutdown()
        thread.join()


class TestShowing:
    @pytest.mark.parametrize("path", ["/", "/?id=1", "/page.css", "/page.js"])
    def test_the_page_is_there(self, browser: Browser, path: str) -> None:
        status, text = browser.send("GET", path)
        assert (status, bool(text)) == (200, True)

    def test_every_collection_is_listed(self, browser: Browser) -> None:
        _, collections = browser.send("GET", "/collections")
        assert [(c["name"], c["records"]) for c in collections] == [
            ("skills", 2),
            ("projects", 2),
            ("notes", 1),
        ]

    def test_each_type_has_its_own_input(self, browser: Browser) -> None:
        kinds = {field["name"]: field["kind"] for field in browser.show()["fields"]}
        assert kinds == {
            "id": "text",
            "name": "text",
            "status": "choice",
            "started": "date",
            "skills": "choices",
            "public": "choice",
            "stars": "text",
            "tags": "items",
            "client": "data",
            "about": "data",
        }

    def test_a_field_says_what_to_fill_in(self, browser: Browser) -> None:
        fields = {field["name"]: field for field in browser.show()["fields"]}
        assert fields["name"]["description"] == "Shown on the page."
        assert fields["name"]["required"]
        assert fields["skills"]["choices"] == ["python", "git"]
        assert (fields["stars"]["required"], fields["stars"]["default"]) == (False, "3")

    def test_a_key_that_fiche_makes_can_stay_empty(self, browser: Browser) -> None:
        fields = {field["name"]: field for field in browser.show()["fields"]}
        assert (fields["id"]["generated"], fields["id"]["required"]) == (True, False)
        assert not fields["name"]["generated"]

    def test_a_default_of_any_type_can_be_shown(self, store: Store, browser: Browser) -> None:
        class Account(Record):
            level: Decimal = Decimal("1.5")
            token: SecretStr = SecretStr("hidden")
            places: frozenset[str] = frozenset({"Ghent"})

        store.add(Account, "accounts.yaml")
        defaults = [field["default"] for field in browser.show("accounts")["fields"]]
        assert defaults == ["1.5", "**********", "[Ghent]"]

    def test_values_look_as_they_are_typed(self, browser: Browser) -> None:
        tool = browser.show()["records"][1]
        assert (tool["key"], tool["file"]) == ("tool", "projects.yaml")
        assert tool["values"] == {
            "id": "tool",
            "name": "Tool",
            "status": "finished",
            "started": "2025-01-01",
            "skills": None,
            "public": "yes",
            "stars": "5",
            "tags": ["a, b", "c"],
            "client": "{city: Ghent}",
            "about": None,
        }

    def test_long_texts_get_more_room(self, browser: Browser, tmp_path: Path) -> None:
        text = PROJECTS.replace("name: Site", "name: |\n    One\n    Two")
        text = text.replace('"a, b"', '"a\\nb"')
        (tmp_path / "projects.yaml").write_text(text)
        kinds = {field["name"]: field["kind"] for field in browser.show()["fields"]}
        assert (kinds["name"], kinds["tags"]) == ("long", "data")

    def test_a_collection_without_a_key_can_only_be_read(self, browser: Browser) -> None:
        notes = browser.show("notes")
        assert notes["key"] is None
        assert [(r["key"], r["values"]) for r in notes["records"]] == [
            (None, {"content": "Hello\n"})
        ]

    def test_problems_are_next_to_their_record(self, browser: Browser, tmp_path: Path) -> None:
        (tmp_path / "projects.yaml").write_text(
            PROJECTS.replace("[python]", "[pyton]").replace("id: tool\n  ", "")
        )
        site, tool = browser.show()["records"]
        assert site["problems"] == ["skills.0: 'pyton' is not in skills, did you mean 'python'?"]
        assert (tool["key"], tool["problems"]) == (None, ["id: missing"])

    def test_a_file_that_can_not_be_read_is_named(self, browser: Browser, tmp_path: Path) -> None:
        (tmp_path / "projects.yaml").write_text("- 1\n- [")
        shown = browser.show()
        assert shown["records"] == []
        assert shown["problems"][0].startswith("projects.yaml: while parsing")

    def test_a_record_that_is_not_a_mapping_has_no_values(
        self, browser: Browser, tmp_path: Path
    ) -> None:
        (tmp_path / "projects.yaml").write_text("- 1\n")
        (record,) = browser.show()["records"]
        assert record["key"] is None
        assert set(record["values"].values()) == {None}


class TestSaving:
    def test_changes_only_those_fields(self, browser: Browser, tmp_path: Path) -> None:
        values = {"status": "finished", "skills": ["python", "git"], "public": "yes"}
        before = {"status": "active", "skills": ["python"], "public": None}
        assert browser.save("site", values, before) == (
            200,
            {"files": ["projects.yaml"], "unused": []},
        )
        assert (tmp_path / "projects.yaml").read_text() == PROJECTS.replace(
            "active", "finished", 1
        ).replace("[python]\n", "[python, git]\n  public: true\n")

    @pytest.mark.parametrize(
        ("field", "value", "expected"),
        [
            pytest.param("tags", ["x", "y, z"], "tags: [\"x\", 'y, z']", id="a list"),
            pytest.param("client", "{city: Mol}", "client: {city: Mol}", id="nested data"),
            pytest.param("about", "{not data", "about: '{not data'", id="a text like data"),
            pytest.param("about", "[a]", "about: '[a]'", id="data that has to be a text"),
        ],
    )
    def test_writes_what_was_typed(
        self, browser: Browser, tmp_path: Path, field: str, value: Any, expected: str
    ) -> None:
        before = browser.show()["records"][1]["values"][field]
        assert browser.save("tool", {field: value}, {field: before})[0] == 200
        assert expected in (tmp_path / "projects.yaml").read_text()

    def test_an_empty_field_is_removed(self, browser: Browser, tmp_path: Path) -> None:
        assert browser.save("site", {"skills": None}, {"skills": ["python"]})[0] == 200
        assert "skills" not in (tmp_path / "projects.yaml").read_text()

    def test_the_text_of_a_markdown_file_is_not_read_as_data(
        self, store: Store, browser: Browser, tmp_path: Path
    ) -> None:
        class Page(Record):
            id: Annotated[str, Key()]
            text: str

        store.add(Page, "pages/*.md", body="text")
        (tmp_path / "pages").mkdir()
        (tmp_path / "pages/a.md").write_text("---\nid: a\n---\nOld\n")
        text = browser.show("pages")["fields"][1]
        assert (text["kind"], text["required"], text["start"]) == ("body", False, "")
        for before, new in [("Old\n", "[a]"), ("[a]\n", None)]:
            assert browser.save("a", {"text": new}, {"text": before}, "pages")[0] == 200
            written = f"{new}\n" if new else ""
            assert (tmp_path / "pages/a.md").read_text() == f"---\nid: a\n---\n{written}"

    def test_a_wrong_value_is_explained_at_its_field(
        self, browser: Browser, tmp_path: Path
    ) -> None:
        values = {"started": "soon", "name": "", "status": "finished"}
        before = {"started": "2026-02-01", "name": "Site", "status": "active"}
        status, answer = browser.save("site", values, before)
        assert status == 422
        assert answer["message"] == "Nothing was saved. Look at started, name."
        assert answer["fields"]["name"] == "This field is required"
        assert "valid date" in answer["fields"]["started"]
        assert (tmp_path / "projects.yaml").read_text() == PROJECTS

    def test_a_wrong_value_is_explained_whatever_its_field_is_called(
        self, browser: Browser
    ) -> None:
        # "status" was once taken for the status of the answer
        status, answer = browser.save("site", {"status": "lost"}, {"status": "active"})
        assert status == 422
        assert answer["fields"] == {"status": "Input should be 'active' or 'finished'"}

    @pytest.mark.parametrize(
        ("field", "value", "before", "message"),
        [
            pytest.param("skills", ["rust"], ["python"], "'rust' is not in skills", id="link"),
            pytest.param("id", "page", "site", "id is the key", id="key"),
            pytest.param("size", "1", None, "no field 'size'", id="unknown field"),
        ],
    )
    def test_what_fiche_set_refuses_is_refused(
        self, browser: Browser, tmp_path: Path, field: str, value: Any, before: Any, message: str
    ) -> None:
        status, answer = browser.save("site", {field: value}, {field: before})
        assert (status, message in answer["message"]) == (422, True), answer
        assert (tmp_path / "projects.yaml").read_text() == PROJECTS

    def test_a_change_in_the_file_meanwhile_is_not_lost(
        self, browser: Browser, tmp_path: Path
    ) -> None:
        text = PROJECTS.replace("Site", "Website")
        (tmp_path / "projects.yaml").write_text(text)
        status, answer = browser.save("site", {"name": "Page"}, {"name": "Site"})
        assert (status, answer["message"]) == (
            409,
            "name changed in the file meanwhile. Reload the page.",
        )
        assert browser.save("page", {"name": "Page"}, {"name": "Site"})[0] == 409
        assert (tmp_path / "projects.yaml").read_text() == text


class TestAdding:
    def test_writes_only_what_was_filled_in(self, browser: Browser, tmp_path: Path) -> None:
        values = {"name": "Garden log", "status": "active", "started": "2026-03-01", "tags": ["a"]}
        empty = {"id": None, "skills": None, "about": ""}
        assert browser.add({**values, **empty}) == (
            200,
            {"files": ["projects.yaml"], "unused": []},
        )
        assert (tmp_path / "projects.yaml").read_text() == PROJECTS + (
            "- id: garden-log\n"
            "  name: Garden log\n"
            "  status: active\n"
            "  started: 2026-03-01\n"
            "  tags: [a]\n"
        )

    def test_required_fields_are_asked_for(self, browser: Browser, tmp_path: Path) -> None:
        status, answer = browser.add({"name": "Garden log", "started": "soon"})
        assert (status, answer["message"]) == (
            422,
            "Nothing was saved. Look at status, started.",
        )
        assert answer["fields"]["status"] == "This field is required"
        assert (tmp_path / "projects.yaml").read_text() == PROJECTS

    def test_a_key_that_exists_is_refused(self, browser: Browser, tmp_path: Path) -> None:
        status, answer = browser.add({"id": "git"}, "skills")
        assert status == 422
        assert "id: 'git' is already used in skills.yaml, record 2" in answer["message"]
        assert (tmp_path / "skills.yaml").read_text() == "- id: python\n- id: git\n"

    def test_a_file_that_does_not_exist_yet_is_made(
        self, store: Store, browser: Browser, tmp_path: Path
    ) -> None:
        class Link(Record):
            url: str

        store.add(Link, "links.yaml")
        assert browser.show("links")["problems"] == ["links.yaml: no files match"]
        assert browser.add({"url": "https://example.com"}, "links")[0] == 200
        assert (tmp_path / "links.yaml").read_text() == "- url: https://example.com\n"

    def test_only_asks_for_a_file_if_that_is_open(self, browser: Browser) -> None:
        assert browser.show()["places"] is None
        notes = browser.show("notes")
        assert (notes["places"], notes["pattern"]) == ([], "notes/*.md")

    def test_a_markdown_file_gets_the_name_that_you_choose(
        self, browser: Browser, tmp_path: Path
    ) -> None:
        assert browser.add({"content": "Hi"}, "notes", "notes/b.md")[0] == 200
        assert (tmp_path / "notes/b.md").read_text() == "---\n---\nHi\n"
        assert browser.add({"content": None}, "notes", "notes/c.md")[0] == 200
        assert (tmp_path / "notes/c.md").read_text() == "---\n---\n"

    @pytest.mark.parametrize(
        ("file", "message"),
        [
            pytest.param(None, "Say which file the record goes to.", id="none"),
            pytest.param("b.md", "b.md doesn't fit the pattern 'notes/*.md'", id="another folder"),
            pytest.param("../b.md", "doesn't fit the pattern", id="outside of the store"),
            pytest.param("notes/a.md", "would hold more than one record", id="one that is full"),
        ],
    )
    def test_a_file_that_does_not_fit_is_refused(
        self, browser: Browser, tmp_path: Path, file: str | None, message: str
    ) -> None:
        status, answer = browser.add({"content": "Hi"}, "notes", file)
        assert (status, message in answer["message"]) == (422, True), answer
        assert [p.name for p in tmp_path.rglob("*.md")] == ["a.md"]

    def test_the_text_starts_with_the_headings_that_it_needs(
        self, store: Store, browser: Browser
    ) -> None:
        class Page(Record):
            text: Annotated[str, Headings("# *", "*", "## Result")]

        store.add(Page, "pages/*.md", body="text")
        assert browser.show("pages")["fields"][0]["start"] == "# \n\n## Result\n"


class TestDeleting:
    @pytest.fixture(autouse=True)
    def tasks(self, store: Store, tmp_path: Path) -> None:
        @store.collection("tasks.yaml")
        class Task(Record):
            title: Annotated[str, Key()]
            project: Annotated[str, Ref("projects", on_delete="cascade")]
            skill: Annotated[str | None, Ref("skills", on_delete="clear")] = None

        (tmp_path / "tasks.yaml").write_text(
            "- {title: Plan, project: tool, skill: git}\n- {title: Draw, project: site}\n"
        )

    def test_first_says_what_it_does(self, browser: Browser, tmp_path: Path) -> None:
        status, answer = browser.delete("tool")
        assert (status, answer["done"]) == (200, False)
        assert answer["effects"] == {
            "deleted": [
                "projects tool (projects.yaml)",
                "tasks Plan (tasks.yaml): project refers to tool",
            ],
            "changed": [],
        }
        assert (tmp_path / "projects.yaml").read_text() == PROJECTS

    def test_then_does_it_if_you_agree(self, browser: Browser, tmp_path: Path) -> None:
        effects = browser.delete("git", "skills")[1]["effects"]
        assert effects["changed"] == ["tasks Plan (tasks.yaml): skill refers to git"]
        status, answer = browser.delete("git", "skills", agreed=effects)
        assert (status, answer["done"], answer["files"]) == (
            200,
            True,
            ["skills.yaml", "tasks.yaml"],
        )
        assert (tmp_path / "skills.yaml").read_text() == "- id: python\n"
        assert "skill" not in (tmp_path / "tasks.yaml").read_text()

    def test_asks_again_if_it_would_do_something_else_by_now(
        self, browser: Browser, tmp_path: Path
    ) -> None:
        effects = browser.delete("tool")[1]["effects"]
        text = "- {title: Plan, project: tool}\n- {title: Draw, project: tool}\n"
        (tmp_path / "tasks.yaml").write_text(text)
        _, answer = browser.delete("tool", agreed=effects)
        assert (answer["done"], len(answer["effects"]["deleted"])) == (False, 3)
        assert (tmp_path / "tasks.yaml").read_text() == text

    def test_names_what_nothing_uses_after_it(
        self, store: Store, browser: Browser, tmp_path: Path
    ) -> None:
        @store.collection("places.yaml", must_be_referenced=True)
        class Place(Record):
            id: Annotated[str, Key()]

        @store.collection("trips.yaml")
        class Trip(Record):
            id: Annotated[str, Key()]
            place: Annotated[str, Ref(Place)]

        (tmp_path / "places.yaml").write_text("- id: ghent\n- id: mol\n")
        (tmp_path / "trips.yaml").write_text("- {id: a, place: ghent}\n- {id: b, place: mol}\n")
        unused = browser.delete("a", "trips")[1]["unused"]
        assert unused == ["places ghent is not used by any record"]

    def test_is_refused_while_another_record_needs_it(
        self, browser: Browser, tmp_path: Path
    ) -> None:
        status, answer = browser.delete("python", "skills")
        assert status == 422
        assert "projects site (projects.yaml): skills.0 refers to python" in answer["message"]
        assert (tmp_path / "skills.yaml").read_text() == "- id: python\n- id: git\n"

    def test_a_record_that_changed_meanwhile_stays(self, browser: Browser, tmp_path: Path) -> None:
        effects = browser.delete("tool")[1]["effects"]
        text = PROJECTS.replace("Tool", "Kit")
        (tmp_path / "projects.yaml").write_text(text)
        status, answer = browser.delete("tool", agreed=effects, before={"name": "Tool"})
        assert (status, answer["message"]) == (
            409,
            "name changed in the file meanwhile. Reload the page.",
        )
        assert (tmp_path / "projects.yaml").read_text() == text


class TestRefusing:
    """Any website that you visit can send requests to this computer."""

    @pytest.mark.parametrize(
        "headers",
        [
            pytest.param({"Origin": "https://example.com"}, id="another website"),
            pytest.param({"Origin": "null"}, id="a page that hides where it is from"),
            pytest.param({"Origin": None}, id="no browser"),
            pytest.param({"Host": "example.com"}, id="a website with this computer's address"),
        ],
    )
    @pytest.mark.parametrize("path", ["/set", "/add", "/delete"])
    def test_only_the_page_can_save(
        self, browser: Browser, tmp_path: Path, path: str, headers: dict[str, str | None]
    ) -> None:
        asked = {
            "collection": "projects",
            "key": "site",
            "values": {"name": "Hacked"},
            "before": {"name": "Site"},
        }
        assert browser.send("POST", path, asked, **headers)[0] == 403
        assert (tmp_path / "projects.yaml").read_text() == PROJECTS

    @pytest.mark.parametrize("header", ["Host", "Origin"])
    def test_other_websites_can_not_read_either(self, browser: Browser, header: str) -> None:
        status, _ = browser.send("GET", "/collections/projects", **{header: "http://example.com"})
        assert status == 403

    @pytest.mark.parametrize(
        ("path", "body", "status"),
        [
            pytest.param("/other", {}, 404, id="another address"),
            pytest.param("/set", "{", 400, id="no JSON"),
            pytest.param("/set", {"collection": "projects"}, 400, id="a part is missing"),
            pytest.param("/set", [], 400, id="a list"),
            pytest.param("/add", {"collection": "projects"}, 400, id="nothing to add"),
            pytest.param("/delete", {"collection": "projects"}, 400, id="nothing to delete"),
        ],
    )
    def test_nonsense_gets_an_error(
        self, browser: Browser, path: str, body: Any, status: int
    ) -> None:
        assert browser.send("POST", path, body)[0] == status

    def test_a_refused_request_still_gets_its_answer(self, browser: Browser) -> None:
        """If the server doesn't read all of it, the connection breaks before the answer."""
        status, answer = browser.send("POST", "/set", "x" * 5_000_000, Origin="null")
        assert (status, answer["message"]) == (403, "this comes from another website")

    def test_a_request_that_is_too_large_is_not_read(self, browser: Browser) -> None:
        status, _ = browser.send("POST", "/set", "", **{"Content-Length": str(10**9)})
        assert status == 400

    def test_unknown_collections_are_named(self, browser: Browser) -> None:
        assert browser.send("GET", "/collections/people") == (
            404,
            {"message": "no collection called people", "fields": {}},
        )


class TestCommand:
    @pytest.fixture(autouse=True)
    def models(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        (tmp_path / "models.py").write_text(
            "from fiche import Collection, Record\n"
            "class Item(Record): name: str\n"
            "ITEMS = Collection(Item, 'items.yaml')\n"
        )
        monkeypatch.chdir(tmp_path)

    @pytest.mark.parametrize(("options", "opened"), [([], 1), (["--no-browser"], 0)])
    def test_opens_the_page_until_you_stop_it(
        self,
        options: list[str],
        opened: int,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        def stop(_: EditServer) -> None:
            raise KeyboardInterrupt

        pages: list[str] = []
        monkeypatch.setattr("webbrowser.open", pages.append)
        monkeypatch.setattr(EditServer, "serve_forever", stop)
        assert main(["edit", "--store", "models.py", *options]) == 0
        address, *_ = capsys.readouterr().out.splitlines()
        assert address.startswith("http://127.0.0.1:")
        assert pages == [address] * opened

    def test_a_port_in_use_is_an_error(self, capsys: pytest.CaptureFixture[str]) -> None:
        with EditServer(Store()) as server, pytest.raises(SystemExit):
            main(["edit", "--store", "models.py", "--port", str(server.port)])
        assert f"can't use port {server.port}" in capsys.readouterr().err
