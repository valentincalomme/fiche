"""What people see and can do on the page of `fiche edit`, in a real browser.

`just test-page` runs this, and fails if any part of page.js didn't run, or if a style in page.css
was for nothing on the page. `just build` runs it on the minified page. The answers of the
server are tested in test_server.py, which needs no browser.
"""

import re
import shutil
import threading
from collections.abc import Generator, Iterator, MutableSequence
from datetime import date
from pathlib import Path
from typing import Annotated, Any, Literal

import pytest
from playwright.sync_api import Browser, Page, expect, sync_playwright
from pydantic import Field

from fiche import Key, Record, Ref, Store, Unique, slug
from fiche._server import EditServer

PAGE = Path(__file__).parents[2] / "src/fiche/_page"
PROJECTS = """\
- id: site # short
  name: Site
  status: active
  started: 2026-02-01
  skills: [python]
  tags: [web]
- id: tool
  name: Tool
  status: finished
"""


class Skill(Record):
    id: Annotated[str, Key()]


class Project(Record):
    id: Annotated[str, Key()]
    name: str = Field(description="Shown on the page.")
    status: Literal["active", "finished"]
    started: date | None = None
    skills: Annotated[list[str], Ref(Skill, on_delete="clear")] = Field(default=[])
    tags: list[str] = Field(default=[])
    stars: int = 3
    client: dict[str, str] | None = None
    about: str = ""


class Trip(Record):
    to: str


class Tag(Record):
    id: Annotated[str, Key(slug("name"))]
    name: str


class Link(Record):
    url: Annotated[str, Unique()]


class Note(Record):
    title: Annotated[str, Key()]
    text: str


# The parts of a file that were used and those that weren't, for each time a browser loaded it
Loads = MutableSequence[list[dict[str, Any]]]


@pytest.fixture(scope="session")
def scripts() -> Loads:
    return []


@pytest.fixture(scope="session")
def styles() -> Loads:
    return []


@pytest.fixture(scope="session")
def browser() -> Generator[Browser]:
    names = ("google-chrome", "google-chrome-stable", "chrome", "chromium", "chromium-browser")
    # Without any, Playwright uses the one from `playwright install chromium`
    installed = next(filter(None, map(shutil.which, names)), None)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=installed)
        yield browser
        browser.close()


@pytest.fixture
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "skills.yaml").write_text("- id: python\n- id: git\n")
    # It refers to git, so that every skill is used
    (tmp_path / "projects.yaml").write_text(PROJECTS + "  skills: [git]\n")
    (tmp_path / "links.yaml").write_text("- url: https://example.com\n")
    (tmp_path / "note.md").write_text("---\ntitle: Pruning\n---\nIn winter.\n")
    (tmp_path / "trips-a.yaml").write_text("- to: Mol\n")
    (tmp_path / "trips-b.yaml").write_text("- to: Ghent\n")
    (tmp_path / "tags.yaml").write_text("[]\n")
    return tmp_path


@pytest.fixture
def server(folder: Path) -> Generator[EditServer]:
    store = Store(folder)
    store.add(Project, "projects.yaml", name="projects")
    store.add(Skill, "skills.yaml", must_be_referenced=True)
    store.add(Link, "links.yaml")
    store.add(Note, "*.md", name="notes", body="text")
    store.add(Trip, "trips-*.yaml", name="trips")
    store.add(Tag, "tags.yaml")
    with EditServer(store) as server:
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
        thread.start()
        yield server
        server.shutdown()
        thread.join()


@pytest.fixture
def page(browser: Browser, server: EditServer, scripts: Loads, styles: Loads) -> Generator[Page]:
    context = browser.new_context(base_url=server.url)
    context.set_default_timeout(5000)
    page = context.new_page()
    errors: list[str] = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    session = context.new_cdp_session(page)
    session.send("Profiler.enable")
    session.send("Profiler.startPreciseCoverage", {"callCount": True, "detailed": True})
    session.send("DOM.enable")
    session.send("CSS.enable")
    session.send("CSS.startRuleUsageTracking")
    yield page
    found = session.send("Profiler.takePreciseCoverage")["result"]
    scripts += [
        [part for function in script["functions"] for part in function["ranges"]]
        for script in found
        if script["url"].endswith("/page.js")
    ]
    # Only page.css is here, because the styles of the browser itself are not tracked
    rules = session.send("CSS.stopRuleUsageTracking")["ruleUsage"]
    styles.append([{**rule, "count": int(rule["used"])} for rule in rules])
    context.close()
    assert errors == []


def row(page: Page, text: str) -> Any:
    return page.get_by_role("row").filter(has_text=text)


def save(page: Page) -> None:
    page.get_by_role("button", name="Save").click()


def message(page: Page) -> Any:
    return page.get_by_role("status")


class TestLooking:
    def test_starts_with_the_first_collection(self, page: Page) -> None:
        page.goto("/")
        expect(page.get_by_role("heading")).to_have_text("projects")
        expect(page).to_have_title("projects - fiche")
        expect(page.get_by_role("navigation").get_by_role("link")).to_have_text(
            ["projects 2", "skills 2", "links 1", "notes 1", "trips 2", "tags 0"]
        )
        expect(page.locator("[aria-current=page]")).to_have_text("projects 2")
        expect(row(page, "Site").get_by_role("cell")).to_have_text(
            ["site", "Site", "active", "2026-02-01", "python", "web", "", "", ""]
        )

    def test_a_click_opens_a_collection_and_then_a_record(self, page: Page) -> None:
        page.goto("/")
        page.get_by_role("link", name="notes").click()
        page.get_by_role("link", name="Pruning").click()
        expect(page).to_have_title("Pruning - fiche")
        page.get_by_role("link", name="Back to notes").click()
        expect(page.get_by_role("heading")).to_have_text("notes")

    def test_records_without_a_key_can_not_be_opened(self, page: Page) -> None:
        page.goto("/#links")
        expect(page.get_by_text("You can't change these here.")).to_be_visible()
        expect(page.get_by_role("main").get_by_role("link")).to_have_text(["Add a record"])

    def test_problems_are_next_to_their_record(self, page: Page, folder: Path) -> None:
        text = (folder / "projects.yaml").read_text()
        (folder / "projects.yaml").write_text(text.replace("finished", "done"))
        page.goto("/")
        problem = "status: Input should be 'active' or 'finished'"
        expect(row(page, "Tool")).to_contain_text(problem)
        page.get_by_role("link", name="tool").click()
        expect(page.get_by_role("main")).to_contain_text(problem)

    def test_a_file_that_can_not_be_read_is_named(self, page: Page, folder: Path) -> None:
        (folder / "skills.yaml").write_text("- id: [")
        page.goto("/#skills")
        expect(page.get_by_role("main")).to_contain_text("skills.yaml: while parsing")

    def test_an_address_that_leads_nowhere_says_so(self, page: Page) -> None:
        page.goto("/#projects/page")
        expect(message(page)).to_have_text("projects has no record page")
        page.goto("/#pages")
        expect(message(page)).to_have_text("no collection called pages")

    def test_says_when_the_command_was_stopped(self, page: Page, server: EditServer) -> None:
        page.goto("/")
        page.route(f"{server.url}collections", lambda route: route.abort())
        page.get_by_role("link", name="notes").click()
        expect(message(page)).to_contain_text("Is it still running in your terminal?")


class TestAForm:
    def test_shows_what_to_fill_in(self, page: Page) -> None:
        page.goto("/#projects/site")
        expect(page.get_by_label("name")).to_have_accessible_description(
            "Shown on the page. Required."
        )
        expect(page.get_by_label("stars")).to_have_accessible_description("If empty: 3.")
        expect(page.get_by_label("tags")).to_have_accessible_description("One on each line.")
        expect(page.get_by_label("client")).to_have_accessible_description(
            re.compile(r"Written as YAML")
        )

    def test_does_not_offer_to_change_a_key(self, page: Page) -> None:
        page.goto("/#notes/Pruning")
        expect(page.get_by_text("Change it with fiche rename")).to_be_visible()
        expect(page.get_by_role("textbox")).to_have_count(1)

    def test_changes_the_text_of_a_markdown_file(self, page: Page, folder: Path) -> None:
        page.goto("/#notes/Pruning")
        expect(page.get_by_label("text")).to_have_value("In winter.\n")
        page.get_by_label("text").fill("# When\n\nIn spring.")
        save(page)
        expect(message(page)).to_have_text("Saved in note.md. You can now commit it.")
        text = "---\ntitle: Pruning\n---\n# When\n\nIn spring.\n"
        assert (folder / "note.md").read_text() == text

    def test_saves_every_kind_of_field(self, page: Page, folder: Path) -> None:
        page.goto("/#projects/site")
        page.get_by_label("name").fill("My site")
        page.get_by_label("status").select_option("finished")
        page.get_by_label("started").fill("2026-03-01")
        page.get_by_label("git").check()
        page.get_by_label("tags").fill("web\n\n food, drinks ")
        page.get_by_label("stars").fill("5")
        page.get_by_label("client").fill("{city: Ghent}")
        save(page)
        expect(message(page)).to_have_text("Saved in projects.yaml. You can now commit it.")
        assert (
            (folder / "projects.yaml")
            .read_text()
            .startswith(
                "- id: site # short\n"
                "  name: My site\n"
                "  status: finished\n"
                "  started: 2026-03-01\n"
                "  skills: [python, git]\n"
                "  tags: [web, 'food, drinks']\n"
                "  stars: 5\n"
                "  client: {city: Ghent}\n"
            )
        )

    def test_an_emptied_field_is_removed(self, page: Page, folder: Path) -> None:
        page.goto("/#projects/site")
        page.get_by_label("started").fill("")
        page.get_by_label("tags").fill("")
        page.get_by_label("python").uncheck()
        save(page)
        expect(message(page)).to_contain_text("Saved in projects.yaml.")
        # It also says that this leaves a skill without a use
        expect(message(page)).to_contain_text("After this, id: 'python' is not used by any record.")
        text = (folder / "projects.yaml").read_text()
        assert text.startswith("- id: site # short\n  name: Site\n  status: active\n- id: tool\n")

    def test_can_only_be_saved_after_a_change(self, page: Page) -> None:
        page.goto("/#projects/site")
        button = page.get_by_role("button", name="Save")
        expect(button).to_be_disabled()
        page.get_by_label("name").fill("Page")
        expect(button).to_be_enabled()
        page.get_by_label("name").fill("Site")
        expect(button).to_be_disabled()

    def test_another_way_to_write_a_value_changes_nothing(self, page: Page, folder: Path) -> None:
        text = (folder / "projects.yaml").read_text() + "  stars: 5\n"
        (folder / "projects.yaml").write_text(text)
        page.goto("/#projects/tool")
        page.get_by_label("stars").fill("05")
        save(page)
        expect(message(page)).to_have_text("Nothing had to change.")
        assert (folder / "projects.yaml").read_text() == text

    def test_explains_a_wrong_value_at_its_field(self, page: Page, folder: Path) -> None:
        page.goto("/#projects/site")
        page.get_by_label("name").fill("")
        page.get_by_label("status").select_option("")
        page.get_by_label("stars").fill("many")
        save(page)
        expect(message(page)).to_have_text("Nothing was saved. Look at name, status, stars.")
        expect(page.get_by_text("This field is required")).to_have_count(2)
        expect(page.get_by_text("Input should be a valid integer")).to_be_visible()
        expect(page.get_by_role("button", name="Save")).to_be_enabled()
        assert (folder / "projects.yaml").read_text().startswith(PROJECTS)

    def test_a_long_text_has_room(self, page: Page, folder: Path) -> None:
        with (folder / "projects.yaml").open("a") as file:
            file.write("  about: |\n    One\n    Two\n")
        page.goto("/#projects/tool")
        assert page.get_by_label("about").evaluate("box => [box.tagName, box.rows]") == [
            "TEXTAREA",
            4,
        ]


class TestAFormForAnInvalidRecord:
    @pytest.fixture(autouse=True)
    def invalid(self, folder: Path) -> None:
        (folder / "projects.yaml").write_text(
            "- id: site\n"
            "  name: Site\n"
            "  status: done\n"
            "  started: next week\n"
            "  skills: [rust]\n"
            "- {id: tool, name: Tool, status: active, skills: python}\n"
        )

    def test_keeps_the_wrong_values_until_you_correct_them(self, page: Page, folder: Path) -> None:
        page.goto("/#projects/site")
        expect(page.get_by_label("status")).to_have_value("done")
        expect(page.get_by_label("started")).to_have_value("next week")
        expect(page.get_by_label("rust")).to_be_checked()
        page.get_by_label("status").select_option("active")
        page.get_by_label("started").fill("2026-03-01")
        page.get_by_label("rust").uncheck()
        page.get_by_label("git").check()
        save(page)
        expect(message(page)).to_contain_text("Saved in projects.yaml.")
        assert "started: 2026-03-01\n  skills: [git]\n" in (folder / "projects.yaml").read_text()

    def test_shows_a_list_that_was_written_as_a_text(self, page: Page) -> None:
        page.goto("/#projects/tool")
        expect(page.get_by_role("group", name="skills").get_by_role("textbox")).to_have_value(
            "python"
        )


def add(page: Page) -> None:
    page.get_by_role("button", name="Add").click()


class TestANewRecord:
    def test_goes_into_the_file_of_the_collection(self, page: Page, folder: Path) -> None:
        page.goto("/")
        page.get_by_role("link", name="Add a record").click()
        expect(page).to_have_title("New in projects - fiche")
        expect(page.get_by_label("Save in")).to_have_count(0)
        page.get_by_label("id").fill("garden")
        page.get_by_label("name").fill("Garden log")
        page.get_by_label("status").select_option("active")
        page.get_by_label("git").check()
        add(page)
        expect(message(page)).to_have_text("Added to projects.yaml. You can now commit it.")
        expect(row(page, "Garden log")).to_be_visible()
        text = "- id: garden\n  name: Garden log\n  status: active\n  skills: [git]\n"
        assert (folder / "projects.yaml").read_text().endswith(text)

    def test_gets_a_file_that_you_name_if_each_has_its_own(self, page: Page, folder: Path) -> None:
        page.goto("/#notes//new")
        expect(page.get_by_label("Save in")).to_have_accessible_description(
            "Required. A file that exists or a new one, which fits *.md."
        )
        page.get_by_label("text").fill("In autumn.")
        page.get_by_label("Save in").fill("planting.md")
        add(page)
        expect(page.get_by_text("This field is required")).to_be_visible()
        page.get_by_label("title").fill("Planting")
        add(page)
        expect(message(page)).to_have_text("Added to planting.md. You can now commit it.")
        text = "---\ntitle: Planting\n---\nIn autumn.\n"
        assert (folder / "planting.md").read_text() == text

    def test_can_go_to_one_of_several_files(self, page: Page, folder: Path) -> None:
        page.goto("/#trips//new")
        names = page.locator("datalist option")
        expect(names).to_have_count(2)  # waits for the page, which evaluate_all does not
        assert names.evaluate_all("all => all.map((one) => one.value)") == [
            "trips-a.yaml",
            "trips-b.yaml",
        ]
        page.get_by_label("to", exact=True).fill("Bruges")
        add(page)
        expect(message(page)).to_contain_text("Say which file the record goes to.")
        page.get_by_label("Save in").fill("trips-b.yaml")
        add(page)
        expect(message(page)).to_contain_text("Added to trips-b.yaml.")
        assert (folder / "trips-b.yaml").read_text() == "- to: Ghent\n- to: Bruges\n"

    def test_says_when_fiche_makes_the_key(self, page: Page) -> None:
        page.goto("/#tags//new")
        expect(page.get_by_label("id")).to_have_accessible_description("If empty, fiche makes one.")

    def test_is_not_lost_when_you_leave(self, page: Page) -> None:
        page.goto("/#notes//new")
        page.get_by_label("Save in").fill("planting.md")
        page.get_by_role("link", name="Back to notes").click()
        expect(message(page)).to_contain_text("Leave again to lose them.")


class TestDeleting:
    def test_shows_what_goes_and_asks_first(self, page: Page, folder: Path) -> None:
        page.goto("/#skills/git")
        page.get_by_role("button", name="Delete").click()
        expect(page.get_by_role("listitem")).to_have_text(
            [
                "skills git (skills.yaml)",
                "projects tool (projects.yaml): skills.0 refers to git",
            ]
        )
        page.get_by_role("button", name="No, keep").click()
        expect(page.get_by_role("listitem")).to_have_count(0)
        assert "git" in (folder / "skills.yaml").read_text()

        page.get_by_role("button", name="Delete").click()
        page.get_by_role("button", name="Yes, delete").click()
        expect(message(page)).to_have_text(
            "Deleted. Changed projects.yaml, skills.yaml. You can now commit it."
        )
        expect(page.get_by_role("heading")).to_have_text("skills")
        assert (folder / "skills.yaml").read_text() == "- id: python\n"

    def test_also_works_when_the_form_has_changes(self, page: Page, folder: Path) -> None:
        page.goto("/#projects/tool")
        page.get_by_label("name").fill("Kit")
        page.get_by_role("button", name="Delete").click()
        expect(page.get_by_role("listitem")).to_have_text(["projects tool (projects.yaml)"])
        page.get_by_role("button", name="Yes, delete").click()
        expect(message(page)).to_contain_text("After this, skills git is not used by any record.")
        assert (folder / "projects.yaml").read_text() == PROJECTS.partition("- id: tool")[0]

    def test_says_why_it_is_refused(self, page: Page, folder: Path) -> None:
        page.goto("/#notes/Pruning")
        page.get_by_role("button", name="Delete").click()
        expect(message(page)).to_contain_text("no files match")
        expect(page.get_by_role("button", name="Delete")).to_be_visible()
        assert (folder / "note.md").exists()


class TestLeaving:
    def test_asks_to_do_it_twice_if_something_is_not_saved(self, page: Page) -> None:
        page.goto("/#projects/site")
        page.get_by_label("name").fill("Page")
        page.get_by_role("link", name="Back to projects").click()
        expect(message(page)).to_have_text(
            "You have changes that are not saved. Leave again to lose them."
        )
        expect(page.get_by_label("name")).to_have_value("Page")
        page.get_by_role("link", name="Back to projects").click()
        expect(page.get_by_role("heading")).to_have_text("projects")
        expect(message(page)).to_be_hidden()

    def test_the_browser_asks_before_it_closes_the_page(self, page: Page) -> None:
        page.goto("/#projects/site")
        page.get_by_label("name").fill("Page")
        with page.expect_event("dialog") as asked:
            page.close(run_before_unload=True)
        assert asked.value.type == "beforeunload"
        asked.value.dismiss()

    def test_is_free_when_nothing_changed(self, page: Page) -> None:
        page.goto("/#projects/site")
        page.get_by_role("link", name="Back to projects").click()
        expect(page.get_by_role("heading")).to_have_text("projects")


def unused(name: str, loads: Loads) -> Iterator[str]:
    """Each piece of a file that none of the browsers used, with its line."""
    source = (PAGE / name).read_text(encoding="utf-8")
    ran = [False] * len(source)
    for parts in loads:
        this = [False] * len(source)
        # From the outside to the inside, because an inner part can differ from what is around it
        for part in sorted(parts, key=lambda r: (r["startOffset"], -r["endOffset"])):
            start, end = int(part["startOffset"]), int(part["endOffset"])
            this[start:end] = [part["count"] > 0] * (end - start)
        ran = [a or b for a, b in zip(ran, this, strict=True)]
    marks = "".join("+" if done else "-" for done in ran)
    for match in re.finditer(r"-+", marks):
        text = source[match.start() : match.end()].strip()
        if re.search(r"\w", text):
            yield f"{name}, line {source.count(chr(10), 0, match.start()) + 1}: {text}"


class TestEverythingIsUsed:
    """These have to be the last tests, because they are about all others."""

    def test_every_part_of_the_script_ran(self, scripts: Loads) -> None:
        assert scripts, "run all of `just test-page`, because this is about the other tests"
        assert list(unused("page.js", scripts)) == [], "test these, or remove them"

    def test_every_style_was_for_something(self, styles: Loads) -> None:
        assert styles, "run all of `just test-page`, because this is about the other tests"
        assert list(unused("page.css", styles)) == [], "show these in a test, or remove them"
