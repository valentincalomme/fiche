"""What you need to teach fiche a file format of your own.

The guide is at https://valentincalomme.github.io/fiche/guides/custom-formats/
"""

from fiche._formats.base import (
    CommentFormat,
    Document,
    FieldFormat,
    Format,
    Lines,
    ListFormat,
    Rows,
    register,
)
from fiche._formats.csv import Delimited
from fiche._formats.records import Found, RawRecord, RewriteError, Value

__all__ = [
    "CommentFormat",
    "Delimited",
    "Document",
    "FieldFormat",
    "Format",
    "Found",
    "Lines",
    "ListFormat",
    "RawRecord",
    "RewriteError",
    "Rows",
    "Value",
    "register",
]
