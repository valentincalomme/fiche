"""What you need to teach fiche a file format of your own.

The guide is at https://valentincalomme.github.io/fiche/guides/custom-formats/
"""

from fiche._formats._base import (
    CommentFormat,
    Document,
    FieldFormat,
    Format,
    Found,
    Lines,
    ListFormat,
    RewriteError,
    Rows,
    register,
)
from fiche._formats._csv import Delimited

__all__ = [
    "CommentFormat",
    "Delimited",
    "Document",
    "FieldFormat",
    "Format",
    "Found",
    "Lines",
    "ListFormat",
    "RewriteError",
    "Rows",
    "register",
]
