"""Typed, validated collections of data files."""

from fiche._collection import Collection, CollectionError, Problem, Records, Source
from fiche._generate import content_hash, slug, uuid
from fiche._headings import Headings
from fiche._store import Ref, Store, StoreData

__all__ = [
    "Collection",
    "CollectionError",
    "Headings",
    "Problem",
    "Records",
    "Ref",
    "Source",
    "Store",
    "StoreData",
    "content_hash",
    "slug",
    "uuid",
]
