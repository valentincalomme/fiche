"""A file at a web address."""

from __future__ import annotations

import hashlib
import re
from dataclasses import KW_ONLY, dataclass
from functools import cached_property
from http.client import HTTPException
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING
from urllib.error import HTTPError
from urllib.parse import unquote, urlsplit
from urllib.request import Request, urlopen

from fiche._remotes.base import Remote, RemoteError
from fiche._version import __version__

if TYPE_CHECKING:
    from datetime import timedelta

SHA256 = re.compile(r"[0-9a-f]{64}")
TIMEOUT = 30  # seconds without an answer


@dataclass(frozen=True)
class Web(Remote):
    """A file at a web address, to use in place of a folder that has only this file.

    @store.collection("rates.csv", root=Web("https://example.com/rates.csv"))

    `file` is what to call it, if the address doesn't end with a name such as rates.csv.

    Each program downloads the file once. With a `max_age`, such as timedelta(hours=1), it uses
    the one from an earlier time if that isn't older. With the `sha256` of the file, it always has
    the same content, and another content is an error.
    """

    url: str
    _: KW_ONLY
    file: str | None = None
    max_age: timedelta | None = None
    sha256: str | None = None

    def __post_init__(self) -> None:
        address = urlsplit(self.url)
        if address.scheme not in ("http", "https") or not address.hostname:
            raise ValueError("a web address starts with https:// and the name of a site")
        name = self._file
        if not PurePosixPath(name).suffix or re.search(r"[/\\:]", name):
            raise ValueError(f'{name!r} is not the name of a file, add one such as file="data.csv"')
        sha256 = self.sha256
        if sha256 is not None and not SHA256.fullmatch(sha256):
            raise ValueError(f"sha256 takes 64 characters from 0 to 9 and a to f, not {sha256!r}")

    def __str__(self) -> str:
        # The rest of an address can have a key in it, as the link of a shared document has
        return f"{urlsplit(self.url).hostname}/{self._file}"

    @property
    def _file(self) -> str:
        return self.file or unquote(urlsplit(self.url).path.rpartition("/")[2])

    @property
    def identity(self) -> str:
        return f"{self.url}\n{self._file}"

    def version(self) -> str:
        return self.sha256 or hashlib.sha256(self._content).hexdigest()

    def name(self, version: str) -> str:
        return f"{urlsplit(self.url).hostname}@{version[:7]}"

    def download(self, version: str, folder: Path) -> None:
        found = hashlib.sha256(self._content).hexdigest()
        if found != version:
            raise RemoteError(f"{self} has changed, its sha256 is now {found}")
        (folder / self._file).write_bytes(self._content)

    @cached_property
    def _content(self) -> bytes:
        # Only https:// and http:// get past __post_init__, and urllib refuses others in a redirect
        # ruff: ignore[suspicious-url-open-usage]
        request = Request(self.url, headers={"User-Agent": f"fiche/{__version__}"})
        try:
            # For the same reason
            # ruff: ignore[suspicious-url-open-usage]
            with urlopen(request, timeout=TIMEOUT) as answer:
                kind = answer.headers.get_content_type()
                content = answer.read()
        except (OSError, HTTPException) as error:
            if isinstance(error, HTTPError):
                error.close()
            raise RemoteError(f"can't read {self}: {error}") from error
        if kind == "text/html":
            # Sites answer with one if you have to log in, and that would look like invalid records
            raise RemoteError(f"{self} is a web page and not a data file, maybe to log in")
        return content
