import hashlib
import os
from collections.abc import Iterator
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import pytest

from fiche import Collection, CollectionError, Record, Remote, RemoteError, Store, Web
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

    def url(self, path: str = "rates.csv") -> str:
        return f"http://127.0.0.1:{self.server_port}/{path}"


class Page(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        site = self.server
        assert isinstance(site, Site)
        site.visits += 1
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
        assert rates(Web(site.url())) == [1.1]
        site.content = NEW
        assert rates(Web(site.url())) == [1.2]

    def test_one_program_downloads_it_once(self, site: Site) -> None:
        """Two collections from one file could otherwise disagree."""
        place = Web(site.url())
        assert rates(place) == rates(place)
        assert site.visits == 1

    def test_a_maximum_age_saves_looking_again(self, site: Site, cache: Path) -> None:
        def latest() -> list[float]:
            return rates(Web(site.url(), max_age=timedelta(hours=2)))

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
        assert rates(Web(site.url(), max_age=age)) == [1.1]
        for _ in range(3):
            later(cache, hours=0.9)
            result = rates(Web(site.url(), max_age=age))
        assert result == [1.1]
        assert site.visits == 2

    def test_a_deleted_file_is_downloaded_again(self, site: Site, cache: Path) -> None:
        age = timedelta(days=1)
        kept = Web(site.url(), max_age=age).path
        kept.parent.rename(cache.parent / "gone")
        assert rates(Web(site.url(), max_age=age)) == [1.1]
        assert site.visits == 2

    def test_old_notes_are_cleaned_up(self, site: Site, cache: Path) -> None:
        assert rates(Web(site.url(), max_age=timedelta(hours=1))) == [1.1]
        later(cache, hours=31 * 24)
        site.content = NEW
        assert rates(Web(site.url())) == [1.2]
        assert len(list(cache.iterdir())) == 1


class TestAFixedFile:
    def test_works_without_a_connection_after_the_first_time(self, site: Site) -> None:
        sha256 = hashlib.sha256(OLD).hexdigest()
        assert rates(Web(site.url(), sha256=sha256)) == [1.1]
        site.status = 500
        assert rates(Web(site.url(), sha256=sha256)) == [1.1]
        assert site.visits == 1

    def test_another_content_is_an_error_that_says_the_new_hash(self, site: Site) -> None:
        place = Web(site.url(), sha256=hashlib.sha256(OLD).hexdigest())
        site.content = NEW
        now = hashlib.sha256(NEW).hexdigest()
        with pytest.raises(RemoteError, match=f"rates.csv has changed, its sha256 is now {now}"):
            rates(place)


class TestTheAddress:
    def test_a_file_can_get_a_name(self, site: Site) -> None:
        """The address of a shared spreadsheet, for example, has none."""
        assert rates(Web(site.url("pub?output=csv"), file="rates.csv")) == [1.1]

    def test_a_name_is_read_as_people_see_it(self) -> None:
        assert str(Web("https://example.com/my%20rates.csv?v=2")) == "example.com/my rates.csv"

    @pytest.mark.parametrize("file", [None, "rates", "../rates.csv", "C:rates.csv"])
    def test_a_name_that_is_not_one_is_refused(self, file: str | None) -> None:
        with pytest.raises(ValueError, match="is not the name of a file"):
            Web("https://example.com/export", file=file)

    @pytest.mark.parametrize("url", ["rates.csv", "file:///etc/rates.csv", "https:///rates.csv"])
    def test_only_websites_are_read(self, url: str) -> None:
        with pytest.raises(ValueError, match="a web address starts with https://"):
            Web(url)

    def test_a_wrong_hash_is_refused_at_once(self) -> None:
        with pytest.raises(ValueError, match="sha256 takes 64 characters"):
            Web("https://example.com/rates.csv", sha256="abc")


class TestMessages:
    def test_a_problem_says_which_file_it_is_in(self, site: Site) -> None:
        site.content = b"currency,rate\nusd,high\n"
        with pytest.raises(CollectionError) as raised:
            rates(Web(site.url()))
        short = hashlib.sha256(site.content).hexdigest()[:7]
        problem = str(raised.value.problems[0])
        assert problem.startswith(f"127.0.0.1@{short}/rates.csv: line 2: rate: Input should be")

    def test_an_error_of_the_site_hides_the_address(self, site: Site) -> None:
        """A key in it must not end up in the log of a CI job."""
        site.status = 404
        with pytest.raises(RemoteError) as raised:
            rates(Web(site.url("rates.csv?key=secret")))
        assert str(raised.value) == "can't read 127.0.0.1/rates.csv: HTTP Error 404: Not Found"

    def test_without_a_connection_there_is_no_older_file(self, site: Site) -> None:
        """Otherwise, nobody would notice that it is out of date."""
        assert rates(Web(site.url())) == [1.1]
        site.shutdown()
        site.server_close()
        with pytest.raises(RemoteError, match=r"can't read 127\.0\.0\.1/rates\.csv: "):
            rates(Web(site.url()))

    def test_a_page_to_log_in_is_not_taken_for_data(self, site: Site) -> None:
        site.kind = "text/html; charset=utf-8"
        with pytest.raises(RemoteError, match="is a web page and not a data file"):
            rates(Web(site.url()))


class TestStores:
    def test_one_collection_can_come_from_elsewhere(self, site: Site, tmp_path: Path) -> None:
        store = Store(tmp_path)
        (tmp_path / "own.csv").write_text("currency,rate\neur,1\n")

        @store.collection("own.csv")
        class Own(Record):
            currency: str
            rate: float

        store.add(Rate, "rates.csv", root=Web(site.url()))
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
