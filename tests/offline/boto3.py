"""Stands in for the library of Amazon, which is a large one to install for a single example.

A bucket is then a folder next to the one of the page.
"""

from io import BytesIO
from pathlib import Path
from types import SimpleNamespace


class Client:
    exceptions = SimpleNamespace(ClientError=LookupError)

    # Boto3 has these names
    # ruff: ignore[non-lowercase-parameter-name]
    def get_object(self, *, Bucket: str, Key: str) -> dict[str, BytesIO]:
        return {"Body": BytesIO((Path("..") / Bucket / Key).read_bytes())}


class Session:
    def __init__(self, *, profile_name: str) -> None:
        """Log in with one of the accounts in the settings of Amazon."""

    def client(self, service: str) -> Client:
        assert service == "s3"
        return Client()
