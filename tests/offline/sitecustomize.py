"""Python imports this by itself in the commands of the documentation.

https://example.com is then a folder next to the one of the page, so that no example needs a
connection.
"""

from email.message import Message
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import OpenerDirector, Request, install_opener
from urllib.response import addinfourl


class Folders(OpenerDirector):
    def open(
        self, fullurl: str | Request, data: object = None, timeout: float | None = None
    ) -> addinfourl:
        url = fullurl if isinstance(fullurl, str) else fullurl.full_url
        address = urlsplit(url)
        content = (Path("..") / str(address.hostname) / address.path[1:]).read_bytes()
        return addinfourl(BytesIO(content), Message(), url)


install_opener(Folders())
