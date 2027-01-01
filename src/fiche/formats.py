"""What you need to teach fiche a file format of your own.

The guide is at https://valentincalomme.github.io/fiche/guides/custom-formats/
"""

from fiche._formats.base import Document, Format, Lists, Settings, lines, register
from fiche._formats.csv import delimited
from fiche._formats.records import Found, RawRecord, RewriteError, Value

__all__ = [
    "Document",
    "Format",
    "Found",
    "Lists",
    "RawRecord",
    "RewriteError",
    "Settings",
    "Value",
    "delimited",
    "lines",
    "register",
]
