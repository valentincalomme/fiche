"""Python imports this by itself in the commands of the documentation.

https://example.com is then a folder next to the one of the page, so that no example needs a
connection.
"""

from email.message import Message
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPSHandler, Request, build_opener, install_opener
from urllib.response import addinfourl


class Folder(HTTPSHandler):
    def https_open(self, req: Request) -> addinfourl:
        address = urlsplit(req.full_url)
        content = (Path("..") / str(address.hostname) / address.path[1:]).read_bytes()
        answer = addinfourl(BytesIO(content), Message(), req.full_url, 200)
        answer.msg = "OK"
        return answer


install_opener(build_opener(Folder))
