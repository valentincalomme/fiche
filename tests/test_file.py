import hashlib
import os
from collections.abc import Iterator, Mapping
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import pytest

from fiche import (
    Collection,
    CollectionError,
    Connector,
    File,
    Http,
    Record,
    Remote,
    RemoteError,
    Store,
)
from fiche.__main__ import main

OLD = b"currency,rate\nusd,1.1\n"
NEW = b"currency,rate\nusd,1.2\n"


class Rate(Record):
    currency: str
    rate: float


class Site(ThreadingHTTPServer):
    """A website with one file, which counts how often someone asks for it."""

    daemon_threads = False  # so that closing it waits for the last answer

    def __init__(self) -> None:
        """Start with the old file."""
        super().__init__(("127.0.0.1", 0), Page)
        self.content = OLD
        self.kind = "text/csv"
        self.status = 200
        self.visits = 0
        self.headers: dict[str, Mapping[str, str]] = {}

    def url(self, path: str = "rates.csv") -> str:
        return f"http://127.0.0.1:{self.server_port}/{path}"


class Page(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        site = self.server
        assert isinstance(site, Site)
        site.visits += 1
        site.headers[self.path] = dict(self.headers)
        if self.path == "/moved/rates.csv":
            self.send_response(302)
            self.send_header("Location", "/rates.csv")
            self.end_headers()
            return
        self.send_response(site.status)
        self.send_header("Content-Type", site.kind)
        self.end_headers()
        self.wfile.write(site.content)

    # The name comes from the class above
    # ruff: ignore[builtin-parameter-shadowing]
    def log_message(self, format: str, *args: object) -> None:
        """Print nothing."""


@pytest.fixture
def site() -> Iterator[Site]:
    with Site() as server:
        thread = Thread(target=server.serve_forever, args=(0.01,))
        thread.start()
        yield server
        server.shutdown()
        thread.join()


@pytest.fixture(autouse=True)
def cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "cache"))
    return tmp_path / "cache/fiche/remote"


def rates(place: Remote) -> list[float]:
    return [r.rate for r in Collection(Rate, "rates.csv", root=place).load()]


def later(cache: Path, hours: float) -> None:
    """Let some time pass for everything that is kept."""
    for kept in cache.iterdir():
        then = kept.stat().st_mtime - hours * 60 * 60
        os.utime(kept, (then, then))


class TestFreshness:
    def test_each_program_gets_the_file_of_now(self, site: Site) -> None:
        assert rates(File(site.url())) == [1.1]
        site.content = NEW
        assert rates(File(site.url())) == [1.2]

    def test_one_program_downloads_it_once(self, site: Site) -> None:
        """Two collections from one file could otherwise disagree."""
        place = File(site.url())
        assert rates(place) == rates(place)
        assert site.visits == 1

    def test_a_maximum_age_saves_looking_again(self, site: Site, cache: Path) -> None:
        def latest() -> list[float]:
            return rates(File(site.url(), max_age=timedelta(hours=2)))

        assert latest() == [1.1]
        site.content = NEW
        later(cache, hours=1)
        assert latest() == [1.1]
        assert site.visits == 1
        later(cache, hours=1.5)
        assert latest() == [1.2]

    def test_it_is_about_when_the_file_was_looked_for(self, site: Site, cache: Path) -> None:
        """Using a file doesn't make it newer."""
        age = timedelta(hours=2)
        assert rates(File(site.url(), max_age=age)) == [1.1]
        for _ in range(3):
            later(cache, hours=0.9)
            result = rates(File(site.url(), max_age=age))
        assert result == [1.1]
        assert site.visits == 2

    def test_a_deleted_file_is_downloaded_again(self, site: Site, cache: Path) -> None:
        age = timedelta(days=1)
        kept = File(site.url(), max_age=age).path
        kept.parent.rename(cache.parent / "gone")
        assert rates(File(site.url(), max_age=age)) == [1.1]
        assert site.visits == 2

    def test_old_notes_are_cleaned_up(self, site: Site, cache: Path) -> None:
        assert rates(File(site.url(), max_age=timedelta(hours=1))) == [1.1]
        later(cache, hours=31 * 24)
        site.content = NEW
        assert rates(File(site.url())) == [1.2]
        assert len(list(cache.iterdir())) == 1


class TestAFixedFile:
    def test_works_without_a_connection_after_the_first_time(self, site: Site) -> None:
        sha256 = hashlib.sha256(OLD).hexdigest()
        assert rates(File(site.url(), sha256=sha256)) == [1.1]
        site.status = 500
        assert rates(File(site.url(), sha256=sha256)) == [1.1]
        assert site.visits == 1

    def test_another_content_is_an_error_that_says_the_new_hash(self, site: Site) -> None:
        place = File(site.url(), sha256=hashlib.sha256(OLD).hexdigest())
        site.content = NEW
        now = hashlib.sha256(NEW).hexdigest()
        with pytest.raises(RemoteError, match=f"rates.csv has changed, its sha256 is now {now}"):
            rates(place)


class TestTheAddress:
    def test_a_file_can_get_a_name(self, site: Site) -> None:
        """The address of a shared spreadsheet, for example, has none."""
        assert rates(File(site.url("pub?output=csv"), file="rates.csv")) == [1.1]

    def test_a_name_is_read_as_people_see_it(self) -> None:
        assert str(File("https://example.com/my%20rates.csv?v=2")) == "example.com/my rates.csv"

    @pytest.mark.parametrize("file", [None, "rates", "../rates.csv", "C:rates.csv"])
    def test_a_name_that_is_not_one_is_refused(self, file: str | None) -> None:
        with pytest.raises(ValueError, match="is not the name of a file"):
            File("https://example.com/export", file=file)

    @pytest.mark.parametrize("url", ["rates.csv", "file:///etc/rates.csv", "C:/rates.csv"])
    def test_a_path_is_not_an_address(self, url: str) -> None:
        with pytest.raises(ValueError, match="an address starts with a protocol and a site"):
            File(url)

    def test_a_wrong_hash_is_refused_at_once(self) -> None:
        with pytest.raises(ValueError, match="sha256 takes 64 characters"):
            File("https://example.com/rates.csv", sha256="abc")


class TestMessages:
    def test_a_problem_says_which_file_it_is_in(self, site: Site) -> None:
        site.content = b"currency,rate\nusd,high\n"
        with pytest.raises(CollectionError) as raised:
            rates(File(site.url()))
        short = hashlib.sha256(site.content).hexdigest()[:7]
        problem = str(raised.value.problems[0])
        assert problem.startswith(f"127.0.0.1@{short}/rates.csv: line 2: rate: Input should be")

    def test_an_error_of_the_site_hides_the_address(self, site: Site) -> None:
        """A key in it must not end up in the log of a CI job."""
        site.status = 404
        with pytest.raises(RemoteError) as raised:
            rates(File(site.url("rates.csv?key=secret")))
        assert str(raised.value) == "can't read 127.0.0.1/rates.csv: HTTP Error 404: Not Found"

    def test_without_a_connection_there_is_no_older_file(self, site: Site) -> None:
        """Otherwise, nobody would notice that it is out of date."""
        assert rates(File(site.url())) == [1.1]
        site.shutdown()
        site.server_close()
        with pytest.raises(RemoteError, match=r"can't read 127\.0\.0\.1/rates\.csv: "):
            rates(File(site.url()))

    def test_a_broken_answer_is_an_error_too(self, site: Site) -> None:
        site.status = 99999
        with pytest.raises(RemoteError, match="the site gave a wrong answer: BadStatusLine"):
            rates(File(site.url()))

    def test_a_page_to_log_in_is_not_taken_for_data(self, site: Site) -> None:
        site.kind = "text/html; charset=utf-8"
        with pytest.raises(RemoteError, match="this is a web page and not a data file"):
            rates(File(site.url()))


class TestLoggingIn:
    def test_a_secret_comes_from_the_environment(
        self, site: Site, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        connector = Http(headers={"Authorization": "Bearer ${RATES_TOKEN}"})
        place = File(site.url(), connector=connector)
        # Only needed from here on, so that a program without this file works without the secret.
        # The line break is what `echo` adds in many a setup.
        monkeypatch.setenv("RATES_TOKEN", "secret\n")
        assert rates(place) == [1.1]
        assert site.headers["/rates.csv"]["Authorization"] == "Bearer secret"

    def test_another_site_does_not_get_it(self, site: Site) -> None:
        """A website can send its visitors to any other one."""
        connector = Http(headers={"X-Api-Key": "secret"})
        assert rates(File(site.url("moved/rates.csv"), connector=connector)) == [1.1]
        assert "X-Api-Key" in site.headers["/moved/rates.csv"]
        assert "X-Api-Key" not in site.headers["/rates.csv"]

    @pytest.mark.parametrize(
        ("value", "message"),
        [
            pytest.param("", "RATES_TOKEN is not set", id="empty"),
            pytest.param("sec\nret", "has characters that a header can't have", id="two lines"),
        ],
    )
    def test_a_wrong_secret_is_an_error_that_does_not_show_it(
        self, value: str, message: str, site: Site, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("RATES_TOKEN", value)
        connector = Http(headers={"X-Api-Key": "$RATES_TOKEN"})
        with pytest.raises(RemoteError, match=message) as raised:
            rates(File(site.url(), connector=connector))
        assert "ret" not in str(raised.value)
        assert site.visits == 0

    def test_a_mistake_in_a_header_is_found_at_once(self) -> None:
        with pytest.raises(ValueError, match="the header X-Api-Key has a"):
            Http(headers={"X-Api-Key": "${RATES_TOKEN"})


class Shouting(Connector):
    """A protocol of our own."""

    def read(self, address: str) -> bytes:
        if "nobody" in address:
            raise OSError("nobody answers")
        return NEW


class TestYourOwnConnector:
    def test_reads_any_protocol(self) -> None:
        assert rates(File("shout://hill/rates.csv", connector=Shouting())) == [1.2]

    def test_its_error_gets_the_name_of_the_file(self) -> None:
        with pytest.raises(RemoteError, match=r"can't read nobody/rates\.csv: nobody answers"):
            rates(File("shout://nobody/rates.csv", connector=Shouting()))

    def test_another_protocol_needs_one(self) -> None:
        with pytest.raises(RemoteError, match="shout:// needs a connector of its own"):
            rates(File("shout://hill/rates.csv"))


class TestStores:
    def test_one_collection_can_come_from_elsewhere(self, site: Site, tmp_path: Path) -> None:
        store = Store(tmp_path)
        (tmp_path / "own.csv").write_text("currency,rate\neur,1\n")

        @store.collection("own.csv")
        class Own(Record):
            currency: str
            rate: float

        store.add(Rate, "rates.csv", root=File(site.url()))
        data = store.load()
        assert [r.currency for r in [*data[Own], *data[Rate]]] == ["eur", "usd"]

    def test_a_folder_elsewhere_on_this_computer_is_your_own(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """It can be changed, unlike what is downloaded."""
        (tmp_path / "shared").mkdir()
        (tmp_path / "shared/rates.csv").write_text("currency,rate\nusd,1\neur,1\n")
        (tmp_path / "data.py").write_text(
            "from fiche import Record, Store\nstore = Store()\n"
            f"@store.collection('rates.csv', root={str(tmp_path / 'shared')!r}, sort='currency')\n"
            "class Rate(Record):\n    currency: str\n    rate: float\n"
        )
        monkeypatch.chdir(tmp_path)
        assert main(["check", "--fix", "--store", "data.py"]) == 0
        assert (tmp_path / "shared/rates.csv").read_text() == "currency,rate\neur,1\nusd,1\n"


class TestYourOwnKind:
    def test_needs_to_say_what_there_is_and_how_to_get_it(self) -> None:
        class Shelf(Remote):
            downloads = 0

            @property
            def identity(self) -> str:
                return "shelf"

            def version(self) -> str:
                return "1"

            def name(self, version: str) -> str:
                return f"shelf/{version}"

            def download(self, version: str, folder: Path) -> None:
                Shelf.downloads += 1
                (folder / "rates.csv").write_text(f"currency,rate\nusd,{version}\n")

        assert rates(Shelf()) == rates(Shelf()) == [1]
        assert Shelf.downloads == 1
        source = Collection(Rate, "rates.csv", root=Shelf()).load()
        assert str(source.source(source[0])) == "shelf/1/rates.csv, line 2"
