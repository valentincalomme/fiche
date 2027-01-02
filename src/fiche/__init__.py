"""Typed, validated collections of data files."""

from fiche._collection import Collection, CollectionError, Records
from fiche._entry import Problem, Source
from fiche._generate import content_hash, slug, uuid
from fiche._headings import Headings
from fiche._markers import Key, Unique
from fiche._record import Record
from fiche._refs import Ref
from fiche._remote import Git, RemoteError
from fiche._store import Store, StoreData
from fiche._version import __version__

__all__ = [
    "Collection",
    "CollectionError",
    "Git",
    "Headings",
    "Key",
    "Problem",
    "Record",
    "Records",
    "Ref",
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
