"""What you need to teach fiche a file format of your own.

The guide is at https://valentincalomme.github.io/fiche/guides/custom-formats/
"""

from fiche._formats.base import Format, Settings, register
from fiche._formats.csv import delimited
from fiche._formats.documents import DocumentLayout, DocumentParser, Loader
from fiche._formats.lines import Line, ListOfOne, lines
from fiche._formats.parts import (
    CommentFinder,
    Editor,
    FieldAdder,
    Layout,
    ListEditor,
    Parser,
    Writer,
)
from fiche._formats.records import Found, RawRecord, RewriteError, Value

__all__ = [
    "CommentFinder",
    "DocumentLayout",
    "DocumentParser",
    "Editor",
    "FieldAdder",
    "Format",
    "Found",
    "Layout",
    "Line",
    "ListEditor",
    "ListOfOne",
    "Loader",
    "Parser",
    "RawRecord",
    "RewriteError",
    "Settings",
    "Value",
    "Writer",
    "delimited",
    "lines",
    "register",
]
