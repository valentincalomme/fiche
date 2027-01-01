"""The local web page of `fiche edit`.

It has the same power over the files as the person who started it, and any website can send
requests to this computer. So it only listens here, and only answers to its own page.
"""

from __future__ import annotations

import json
import os
import threading
from collections.abc import Mapping
from contextlib import contextmanager
from datetime import date, datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler
from importlib import resources
from pathlib import Path
from socketserver import ThreadingTCPServer
from typing import TYPE_CHECKING, Any, get_args, get_origin
from urllib.parse import unquote

import yaml
from pydantic import BaseModel
from pydantic_core import to_jsonable_python

from fiche._entry import Source, file_name
from fiche._fix import write
from fiche._formats.yaml import yaml_scalar
from fiche._links import plan_delete, plan_set
from fiche._move import MoveError, open_places, plan_add
from fiche._paths import from_here, near
from fiche._questions import (
    Question,
    bare,
    find_errors,
    first_text,
    is_generated,
    question,
    read_answer,
)
from fiche._reader import Reader

if TYPE_CHECKING:
    from collections.abc import Callable, Generator, Iterable, Sequence

    from fiche._collection import Collection
    from fiche._entry import Entry, Problem
    from fiche._links import Effect
    from fiche._store import Store

HOST = "127.0.0.1"
PAGE = {
    "/": ("index.html", "text/html"),
    "/page.css": ("page.css", "text/css"),
    "/page.js": ("page.js", "text/javascript"),
}
HEADERS = {
    # The browser panel of VS Code shows the page in a frame. No website may do that, because
    # it could make you click on something that you don't see.
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; "
    "connect-src 'self'; img-src data:; base-uri 'none'; form-action 'none'; "
    "frame-ancestors 'self' http://localhost:* http://127.0.0.1:* vscode-webview: vscode-file:",
    "X-Content-Type-Options": "nosniff",
    "Cache-Control": "no-store",
}
LONG = 60  # letters that still fit in a field of one line
LARGEST = 10_000_000  # bytes that a request can have


class RequestError(Exception):
    """A request that isn't done, with the reason for each field if there is one."""

    def __init__(
        self, status: HTTPStatus, message: str, fields: Mapping[str, str] | None = None
    ) -> None:
        super().__init__(message)
        self.status = status
        self.fields = dict(fields or {})


class EditServer(ThreadingTCPServer):
    """Serves the page. With port 0, the system picks a free one."""

    daemon_threads = True
    # On Windows, this would let two programs use the same port
    allow_reuse_address = os.name != "nt"

    def __init__(self, store: Store, port: int = 0) -> None:
        super().__init__((HOST, port), _Handler)
        self.store = store
        self.saving = threading.Lock()  # each change starts from the files as they are then
        self.port: int = self.server_address[1]
        self.url = f"http://{HOST}:{self.port}/"


class _Handler(BaseHTTPRequestHandler):
    @property
    def _site(self) -> EditServer:
        assert isinstance(self.server, EditServer)
        return self.server

    # The names of these two come from the class above
    def do_GET(self) -> None:
        # VS Code puts a number behind a question mark in the address
        path = self.path.partition("?")[0]
        if path in PAGE:
            name, kind = PAGE[path]
            text = resources.files("fiche").joinpath("_page", name).read_text(encoding="utf-8")
            self._answer(lambda: text, kind=kind)
        elif path == "/collections":
            self._answer(lambda: list_collections(self._site.store))
        else:
            _, _, name = path.partition("/collections/")
            name = unquote(name)
            self._answer(lambda: show_collection(self._site.store, name))

    def do_POST(self) -> None:
        length = self.headers["Content-Length"] or ""
        # Also read what is refused, or the connection breaks before the browser has the reason
        fits = length.isdecimal() and int(length) <= LARGEST
        body = self.rfile.read(int(length)) if fits else None
        self._answer(lambda: self._save(body))

    def _save(self, body: bytes | None) -> dict[str, Any]:
        # Only a browser sends this, and a page can't change it
        if self.headers["Origin"] is None:
            raise RequestError(HTTPStatus.FORBIDDEN, "only the page itself can save")
        if self.path not in ("/set", "/add", "/delete"):
            raise RequestError(HTTPStatus.NOT_FOUND, "there is nothing here")
        if body is None:
            raise RequestError(HTTPStatus.BAD_REQUEST, "this request is too large")
        try:
            change = self._change(json.loads(body))
        except (KeyError, TypeError, ValueError) as error:
            raise RequestError(HTTPStatus.BAD_REQUEST, "can't read this request") from error
        with self._site.saving:
            return change(self._site.store)

    def _change(self, asked: Any) -> Callable[[Store], dict[str, Any]]:
        """What a request asks for. Raises an error if a part of it is missing."""
        name = str(asked["collection"])
        if self.path == "/add":
            new, file = dict(asked["values"]), str(asked["file"] or "")
            return lambda store: add(store, name, new, file)
        key, before = str(asked["key"]), dict(asked["before"])
        if self.path == "/delete":
            agreed = asked["agreed"]
            return lambda store: delete(store, name, key, before, agreed)
        values = dict(asked["values"])
        return lambda store: save(store, name, key, values, before)

    def _answer(self, make: Any, kind: str = "application/json") -> None:
        status = HTTPStatus.OK
        try:
            self._refuse_others()
            result = make()
        except RequestError as error:
            status, kind = error.status, "application/json"
            result = {"message": from_here(str(error)), "fields": error.fields}
        text = json.dumps(result) if kind == "application/json" else str(result)
        data = text.encode()
        self.send_response(status)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        for header, value in HEADERS.items():
            self.send_header(header, value)
        self.end_headers()
        self.wfile.write(data)

    def _refuse_others(self) -> None:
        hosts = {f"{name}:{self._site.port}" for name in (HOST, "localhost")}
        # A website can give its own name this computer's address, but its name is still here
        if self.headers["Host"] not in hosts:
            raise RequestError(HTTPStatus.FORBIDDEN, f"open {self._site.url} instead")
        origin = self.headers["Origin"]
        if origin is not None and origin not in {f"http://{host}" for host in hosts}:
            raise RequestError(HTTPStatus.FORBIDDEN, "this comes from another website")

    # The name comes from the class above
    # ruff: ignore[builtin-parameter-shadowing]
    def log_message(self, format: str, *args: Any) -> None:
        """Print nothing. The page itself shows what goes wrong."""


def list_collections(store: Store) -> list[dict[str, Any]]:
    entries, _ = store._read()
    return [{"name": name, "records": len(entries[name])} for name in store.collections]


def show_collection(store: Store, name: str) -> dict[str, Any]:
    """The questions for a collection's fields, and the answers that its records have now."""
    collection = _find_collection(store, name)
    entries, problems = store._read()
    places = {entry.source.place for entry in entries[name]}
    patterns = {collection.root / collection.pattern, *Reader(collection).paths()}
    questions = _questions(store, collection)
    body = collection.body
    return {
        "name": name,
        "key": file_name(collection.model, collection.key) if collection.key else None,
        "pattern": collection.pattern,
        "places": open_places(collection),
        "fields": [
            {
                "name": asked.name,
                "description": asked.description,
                "kind": _kind(collection, asked, entries[name]),
                "choices": asked.choices,
                "target": asked.target,
                "required": _is_required(collection, asked),
                "generated": is_generated(collection, asked.field),
                "start": first_text(collection, asked.field) if asked.field == body else None,
                "default": _default(collection, asked),
            }
            for asked in questions
        ],
        "records": [
            {
                "key": _key(collection, entry),
                "file": near(entry.source.path),
                "values": {q.name: _shown(q, entry) for q in questions},
                "problems": [
                    _words(p) for p in problems if (p.path, p.where) == entry.source.place
                ],
            }
            for entry in entries[name]
        ],
        "problems": [
            f"{near(p.path)}: {_words(p)}"
            for p in problems
            if p.path in patterns and (p.path, p.where) not in places
        ],
    }


def save(
    store: Store, name: str, key: str, values: Mapping[str, Any], before: Mapping[str, Any]
) -> dict[str, Any]:
    """Change the fields in `values`, unless a file has something else than `before` by now."""
    collection = _find_collection(store, name)
    asked = _questions(store, collection)
    _refuse_changed(collection, asked, key, before)
    given = _given(collection, asked, values)
    with _refused():
        setting = plan_set(store, name, key, given, [n for n in values if n not in given])
        write(setting.changes)
    return {"files": [near(c.path) for c in setting.changes], "unused": setting.unused}


def add(store: Store, name: str, values: Mapping[str, Any], file: str) -> dict[str, Any]:
    """Add a record. `file` is where, if the collection leaves that open."""
    collection = _find_collection(store, name)
    asked = _questions(store, collection)
    given = _given(collection, asked, {**{q.name: None for q in asked}, **values})
    if collection.body is not None:
        given.setdefault(file_name(collection.model, collection.body), "")
    if not file and open_places(collection) is not None:
        message = "Nothing was saved. Say which file the record goes to."
        raise RequestError(HTTPStatus.UNPROCESSABLE_ENTITY, message)
    with _refused():
        source = Source(Path("new record"), "")
        addition = plan_add(store, name, [(given, source)], typed=False, file=file or None)
        write(addition.changes)
    return {"files": [near(c.path) for c in addition.changes], "unused": []}


def delete(
    store: Store, name: str, key: str, before: Mapping[str, Any], agreed: Any
) -> dict[str, Any]:
    """Delete a record, if `agreed` is exactly what that does. Otherwise, only say what it does."""
    collection = _find_collection(store, name)
    _refuse_changed(collection, _questions(store, collection), key, before)
    with _refused():
        deletion = plan_delete(store, name, [key])
        effects = {
            "deleted": [_effect(e) for e in deletion.deleted],
            "changed": [_effect(e) for e in deletion.cleared],
        }
        done = agreed == effects
        if done:
            write(deletion.changes)
    return {
        "done": done,
        "effects": effects,
        "files": [near(c.path) for c in deletion.changes],
        "unused": [f"{label} is not used by any record" for label in deletion.unused],
    }


def _effect(effect: Effect) -> str:
    reason = f": {effect.reason}" if effect.reason else ""
    return f"{effect.name} {effect.label} ({near(effect.path)}){reason}"


@contextmanager
def _refused() -> Generator[None]:
    """Tell the page why a change can't be made."""
    try:
        yield
    except (MoveError, OSError) as error:
        raise RequestError(HTTPStatus.UNPROCESSABLE_ENTITY, str(error)) from error


def _refuse_changed(
    collection: Collection[Any], asked: Iterable[Question], key: str, before: Mapping[str, Any]
) -> None:
    """Stop if the files have something else by now than what the page shows."""
    entry = next((e for e in Reader(collection).read()[0] if _key(collection, e) == key), None)
    if entry is None:
        raise RequestError(
            HTTPStatus.CONFLICT, f"{key} is no longer in the files. Reload the page."
        )
    changed = [q.name for q in asked if q.name in before and _shown(q, entry) != before[q.name]]
    if changed:
        message = f"{', '.join(changed)} changed in the file meanwhile. Reload the page."
        raise RequestError(HTTPStatus.CONFLICT, message)


def _given(
    collection: Collection[Any], questions: Iterable[Question], values: Mapping[str, Any]
) -> dict[str, Any]:
    """The values to write for what was filled in, without the fields that are empty."""
    asked = {q.name: q for q in questions}
    given, wrong = {}, {}
    for field, answer in values.items():
        if answer in (None, "", []):
            if field in asked and _is_required(collection, asked[field]):
                wrong[field] = "This field is required"
            continue
        given[field] = answer
        if field in asked:
            given[field], error = _read(collection, asked[field], answer)
            if error is not None:
                wrong[field] = error
    if wrong:
        message = f"Nothing was saved. Look at {', '.join(wrong)}."
        raise RequestError(HTTPStatus.UNPROCESSABLE_ENTITY, message, wrong)
    return given


def _is_required(collection: Collection[Any], asked: Question) -> bool:
    # A Markdown file without text has an empty text, and the model decides if that is fine
    return asked.required and asked.field != collection.body


def _find_collection(store: Store, name: str) -> Collection[Any]:
    if name not in store.collections:
        raise RequestError(HTTPStatus.NOT_FOUND, f"no collection called {name}")
    return store.collections[name]


def _questions(store: Store, collection: Collection[Any]) -> list[Question]:
    return [question(store, collection, field) for field in collection.model.model_fields]


def _key(collection: Collection[Any], entry: Entry[Any]) -> str | None:
    """The key as it is in the file. A record without one can't be found again to change it."""
    if collection.key is None or entry.generated is not None:
        return None
    value = entry.value(collection.model, collection.key)
    return None if value is None else str(getattr(value, "value", value))


def _words(problem: Problem) -> str:
    return from_here(f"{problem.message}{f', {problem.hint}' if problem.hint else ''}")


def _kind(collection: Collection[Any], asked: Question, entries: Sequence[Entry[Any]]) -> str:
    """How the page asks for a field."""
    if asked.field == collection.body:
        return "body"
    if asked.choices or asked.target:
        return "choices" if asked.many else "choice"
    kind = bare(collection.model.model_fields[asked.field].annotation)
    answers = [_shown(asked, entry) for entry in entries]
    if asked.many:
        # A box with an item on each line can't show an item of several lines
        simple = all(isinstance(a, list) and "\n" not in "".join(a) for a in answers if a)
        return "items" if simple and all(map(_is_simple, get_args(kind)[:1])) else "data"
    if not _is_simple(kind):
        return "data"
    if kind is date:
        return "date"
    long = any("\n" in a or len(a) > LONG for a in answers if isinstance(a, str))
    return "long" if long else "text"


def _is_simple(kind: Any) -> bool:
    """Whether a value is written as one word or text, and not as nested data."""
    kind = bare(kind)
    nested = (BaseModel, Mapping, list, set, frozenset, tuple)
    return get_origin(kind) is None and isinstance(kind, type) and not issubclass(kind, nested)


def _default(collection: Collection[Any], asked: Question) -> str:
    info = collection.model.model_fields[asked.field]
    if info.is_required() or not info.default or asked.field == collection.body:
        return ""
    # Unlike a value from a file, this can be of any type. A secret one becomes asterisks.
    return _text(asked, to_jsonable_python(info.default, fallback=str))


def _shown(asked: Question, entry: Entry[Any]) -> str | list[str] | None:
    """A field of a record as the page shows it, or None if it isn't in the file."""
    value = entry.raw.get(asked.name) if isinstance(entry.raw, dict) else None
    if value is None:
        return None
    if asked.choices == ["yes", "no"] and entry.record is not None:
        value = getattr(entry.record, asked.field)  # a CSV file can have 1 or true
    if (
        asked.many
        and isinstance(value, list)
        and not any(isinstance(v, (dict, list)) for v in value)
    ):
        return [_text(asked, item) for item in value]
    return _text(asked, value)


def _text(asked: Question, value: Any) -> str:
    if isinstance(value, bool) and asked.choices == ["yes", "no"]:
        return "yes" if value else "no"
    value = getattr(value, "value", value)  # an enum as it is written
    if isinstance(value, (str, date, datetime)):
        return str(value)
    return yaml_scalar(value, None)


def _read(collection: Collection[Any], asked: Question, answer: Any) -> tuple[Any, str | None]:
    if isinstance(answer, str) and (answer[:1] not in ("[", "{") or asked.field == collection.body):
        return read_answer(collection, asked.field, answer)
    value = answer
    if isinstance(answer, str):
        try:
            value = yaml.safe_load(answer)
        except yaml.YAMLError:
            return read_answer(collection, asked.field, answer)
    errors = [m for loc, m in find_errors(collection, {asked.name: value}) if loc == asked.name]
    if errors and isinstance(answer, str):
        return read_answer(collection, asked.field, answer)
    return value, errors[0] if errors else None
