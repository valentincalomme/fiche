"""Reads from websites."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from http.client import HTTPException
from string import Template
from typing import TYPE_CHECKING
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from fiche._remotes.connector import Connector
from fiche._version import __version__

if TYPE_CHECKING:
    from collections.abc import Mapping

TIMEOUT = 30  # seconds without an answer


@dataclass(frozen=True)
class Http(Connector):
    """Reads from websites, and can log in with headers.

    Http(headers={"Authorization": "Bearer ${RATES_TOKEN}"})

    ${RATES_TOKEN} is the value of that environment variable. It is looked up when the file is
    needed, so the secret itself is never in the code.
    """

    headers: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for name, value in self.headers.items():
            if not Template(value).is_valid():
                raise ValueError(f"the header {name} has a $ that is not part of ${{NAME}}")

    def read(self, address: str) -> bytes:
        scheme = urlsplit(address).scheme
        if scheme not in ("http", "https"):
            raise OSError(f"{scheme}:// needs a connector of its own")
        # The line above only lets websites through, and urllib refuses others in a redirect
        # ruff: ignore[suspicious-url-open-usage]
        request = Request(address, headers={"User-Agent": f"fiche/{__version__}"})
        for name, value in self.headers.items():
            # A site can send us on to another one, which must not get the secret
            request.add_unredirected_header(name, _filled_in(value))
        try:
            # For the same reason
            # ruff: ignore[suspicious-url-open-usage]
            with urlopen(request, timeout=TIMEOUT) as answer:
                kind = answer.headers.get_content_type()
                content = answer.read()
        except HTTPError as error:
            error.close()
            raise
        except HTTPException as error:
            raise OSError(f"the site gave a wrong answer: {error!r}") from error
        if kind == "text/html":
            # Sites answer with one if you have to log in, and that would look like invalid records
            raise OSError("this is a web page and not a data file, maybe to log in")
        return content


def _filled_in(text: str) -> str:
    template = Template(text)
    return template.substitute({name: _secret(name) for name in template.get_identifiers()})


def _secret(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise OSError(f"the environment variable {name} is not set")
    if not (value.isascii() and value.isprintable()):
        # Python would show the value in its error
        raise OSError(f"the environment variable {name} has characters that a header can't have")
    return value
