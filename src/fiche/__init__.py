"""Typed, validated collections of data files."""

from fiche._collection import Collection, CollectionError, Records
from fiche._entry import Problem, Source
from fiche._generate import content_hash, slug, uuid
from fiche._headings import Headings
from fiche._markers import Key, Unique
from fiche._record import Record
from fiche._refs import Ref
from fiche._remotes.base import Remote, RemoteError
from fiche._remotes.connector import Connector
from fiche._remotes.file import File
from fiche._remotes.git import Git
from fiche._remotes.http import Http
from fiche._store import Store, StoreData
from fiche._version import __version__

__all__ = [
    "Collection",
    "CollectionError",
    "Connector",
    "File",
    "Git",
    "Headings",
    "Http",
    "Key",
    "Problem",
    "Record",
    "Records",
    "Ref",
    "Remote",
    "RemoteError",
    "Source",
    "Store",
    "StoreData",
    "Unique",
    "__version__",
    "content_hash",
    "slug",
    "uuid",
]
