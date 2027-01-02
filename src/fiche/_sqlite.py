"""Write records to a SQLite database, to query them with SQL.

The files stay the source. The database is rebuilt from them, and changes to it are lost.
"""

from __future__ import annotations

import json
import sqlite3
import tempfile
from contextlib import closing, contextmanager
from datetime import UTC
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fiche._errors import FicheError
from fiche._history import read_history, versions
from fiche._refs import field_ref, target_name

if TYPE_CHECKING:
    from collections.abc import Generator, Iterable, Mapping, Sequence
    from datetime import datetime

    from fiche._collection import Collection, Records

# Marks databases made here, so that no other database is ever replaced.
APPLICATION_ID = 0x46494348  # "FICH"


class SqliteError(FicheError):
    pass


def write_database(
    collections: Mapping[str, Collection[Any]],
    records: Mapping[str, Records[Any]],
    path: Path,
    with_source: bool,
    with_history: bool,
) -> list[str]:
    if str(path) == ":memory:":  # which sqlite3.connect() accepts, but would be a file here
        raise SqliteError(
            "a database in memory only works from Python: "
            'store.load().to_sqlite(sqlite3.connect(":memory:"))'
        )
    if path.exists() and not _is_ours(path):
        raise SqliteError(
            f"{path.as_posix()} exists and was not made by this command, so it was left alone"
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        new = Path(folder) / "new.db"
        with closing(sqlite3.connect(new)) as database:
            database.execute(f"PRAGMA application_id = {APPLICATION_ID}")
            notes = add_tables(collections, records, database, with_source, with_history)
        new.replace(path)
    return notes


def add_tables(
    collections: Mapping[str, Collection[Any]],
    records: Mapping[str, Records[Any]],
    database: sqlite3.Connection,
    with_source: bool,
    with_history: bool,
) -> list[str]:
    """Add all tables to an open database, or none of them if something is wrong.

    Returns what the user should know about the history.
    """
    notes: list[str] = []
    try:
        with _all_or_nothing(database):
            for name, collection in collections.items():
                _create(database, collections, name, collection, with_source)
            for name, collection in collections.items():
                _fill(database, collections, name, collection, records[name], with_source)
            for name, collection in collections.items():
                if with_history and collection.is_remote:
                    notes.append(f"{name} has no history here, because it is in another repository")
                elif with_history and collection.key is not None:
                    notes += _add_history(database, name, collection)
            for name in collections:
                # Only these tables, because others may have had broken references before
                broken = _first_row(database, f"PRAGMA foreign_key_check({_name(name)})")
                if broken:
                    raise SqliteError(f"table {broken[0]} refers to a missing row in {broken[2]}")
    except (sqlite3.Error, OverflowError) as error:
        raise SqliteError(f"can't write the database: {error}") from error
    return notes


@contextmanager
def _all_or_nothing(database: sqlite3.Connection) -> Generator[None]:
    # Unlike a transaction, a savepoint also works inside of one that the caller started. That one
    # stays open. Without one, RELEASE commits.
    database.execute("SAVEPOINT fiche")
    # A record can be written before the one it refers to
    (deferred,) = _first_row(database, "PRAGMA defer_foreign_keys")
    database.execute("PRAGMA defer_foreign_keys = ON")
    end = (f"PRAGMA defer_foreign_keys = {deferred}", "RELEASE fiche")
    try:
        yield
    except BaseException:
        if database.in_transaction:  # SQLite already ended it if the disk is full, for example
            for sql in ("ROLLBACK TO fiche", *end):
                database.execute(sql)
        raise
    for sql in end:
        database.execute(sql)


def _first_row(database: sqlite3.Connection, sql: str) -> Any:
    cursor = database.cursor()
    cursor.row_factory = None  # the caller's connection may return rows as something else
    return cursor.execute(sql).fetchone()


def _is_ours(path: Path) -> bool:
    # The application ID is at a fixed place in the file's header.
    with path.open("rb") as file:
        header = file.read(72)
    return header[:15] == b"SQLite format 3" and header[68:72] == APPLICATION_ID.to_bytes(4, "big")


def _create(
    database: sqlite3.Connection,
    collections: Mapping[str, Collection[Any]],
    name: str,
    collection: Collection[Any],
    with_source: bool,
) -> None:
    schema = collection.model.model_json_schema(by_alias=False, mode="serialization")
    if "$ref" in schema:  # a model that contains itself
        schema = {**schema["$defs"][schema["$ref"].rsplit("/", 1)[1]], "$defs": schema["$defs"]}
    parts = [
        _column(field, schema["properties"][field], schema, field == collection.key)
        for field in collection.model.model_fields
    ]
    if with_source:
        parts += ['"_file" TEXT', '"_position" TEXT']
    # Like `unique`, SQLite allows repeats where one of the values is empty.
    parts += [f"UNIQUE ({', '.join(map(_name, fields))})" for fields in collection.unique]
    for field, (target, many) in _references(collections, collection).items():
        if not many:
            parts.append(f"FOREIGN KEY ({_name(field)}) {_target(collections, target)}")
    database.execute(f"CREATE TABLE {_name(name)} ({', '.join(parts)})")

    # SQLite makes an index for each key and unique constraint, but not for foreign keys. One on
    # several columns also helps to look up its first.
    indexed = {collection.key, *(fields[0] for fields in collection.unique)}
    for field, (target, many) in _references(collections, collection).items():
        if not many and field not in indexed:
            _index(database, name, field)
        if many and collection.key is not None:
            database.execute(
                f"CREATE TABLE {_name(f'{name}_{field}')} ("
                f'"record" NOT NULL {_target(collections, name)}, '
                f'"position" INTEGER NOT NULL, '
                f'"target" NOT NULL {_target(collections, target)}, '
                f'PRIMARY KEY ("record", "position"))'
            )
            _index(database, f"{name}_{field}", "target")


def _index(database: sqlite3.Connection, table: str, column: str) -> None:
    # Indexes and tables share their names, and the dot keeps this one apart from any collection
    name = _name(f"{table}.{column}")
    database.execute(f"CREATE INDEX {name} ON {_name(table)} ({_name(column)})")


def _fill(
    database: sqlite3.Connection,
    collections: Mapping[str, Collection[Any]],
    name: str,
    collection: Collection[Any],
    records: Records[Any],
    with_source: bool,
) -> None:
    lists = [field for field, (_, many) in _references(collections, collection).items() if many]
    for record in records:
        row = record.model_dump(mode="json", include=set(collection.model.model_fields))
        values = [_value(row[field]) for field in collection.model.model_fields]
        if with_source:
            source = records.source(record)
            values += [source.path.relative_to(collection.root).as_posix(), source.position]
        _insert(database, name, values)
        if collection.key is not None:
            for field in lists:
                for position, target in enumerate(row[field] or []):
                    _insert(database, f"{name}_{field}", [row[collection.key], position, target])


def _add_history(database: sqlite3.Connection, name: str, collection: Collection[Any]) -> list[str]:
    """Add a table with every version of the records, and return notes on what isn't in it."""
    table = f"{name}_history"
    # "commit" can't be the name of a column without quotes
    database.execute(
        f"CREATE TABLE {_name(table)} ("
        "key TEXT NOT NULL, valid_from TEXT NOT NULL, valid_to TEXT, "
        "commit_id TEXT NOT NULL, data TEXT NOT NULL)"
    )
    _index(database, table, "key")
    history = read_history(collection, name)
    for v in versions(collection, history):
        end = None if v.end is None else _time(v.end)
        _insert(database, table, [v.key, _time(v.start), end, v.commit, v.data])
    return history.notes()


def _time(value: datetime) -> str:
    # The format and time zone of SQLite's own datetime(), so that comparing them as text works
    return f"{value.astimezone(UTC):%Y-%m-%d %H:%M:%S}"


def _insert(database: sqlite3.Connection, table: str, values: Sequence[Any]) -> None:
    marks = ", ".join("?" * len(values))
    # _name() quotes the table, and the values go in separately
    # ruff: ignore[suspicious-sql-string-construction]
    database.execute(f"INSERT INTO {_name(table)} VALUES ({marks})", values)


def _references(
    collections: Mapping[str, Collection[Any]], collection: Collection[Any]
) -> dict[str, tuple[str, bool]]:
    result = {}
    for field, info in collection.model.model_fields.items():
        found = field_ref(info.annotation, info.metadata)
        if found is not None:
            result[field] = (target_name(collections, found[0].collection), found[1])
    return result


def _target(collections: Mapping[str, Collection[Any]], name: str) -> str:
    key = collections[name].key
    assert key is not None  # Store checks this
    return f"REFERENCES {_name(name)} ({_name(key)})"


def _column(field: str, schema: Mapping[str, Any], root: Mapping[str, Any], is_key: bool) -> str:
    kinds = _alternatives(schema, root)
    # Pydantic doesn't check defaults, so `name: str = None` can be empty as well
    optional = schema.get("default", ...) is None or any(map(_can_be_null, kinds))
    parts = [_name(field), _column_type(kinds)]
    if is_key:
        parts.append("PRIMARY KEY")
    if not optional:
        parts.append("NOT NULL")  # also for a key, because SQLite allows empty ones
    # With one pair of parentheses, SQLite's error has only the name of the column and not the rule
    parts += [f"CHECK (({condition}))" for condition in _conditions(field, kinds)]
    return " ".join(filter(None, parts))


def _alternatives(schema: Mapping[str, Any], root: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    """The kinds of values that a field can hold, such as text and null."""
    if "$ref" in schema:
        return _alternatives(root["$defs"][schema["$ref"].rsplit("/", 1)[1]], root)
    options = schema.get("anyOf") or schema.get("oneOf")
    return [a for option in options for a in _alternatives(option, root)] if options else [schema]


def _can_be_null(kind: Mapping[str, Any]) -> bool:
    if "enum" in kind:
        return None in kind["enum"]
    return kind.get("type", "null") == "null"  # without a type, it can be anything


def _column_type(kinds: Iterable[Mapping[str, Any]]) -> str:
    """A column type, or none if the field can hold several kinds of values."""
    names = {"integer": "INTEGER", "boolean": "INTEGER", "number": "REAL"}
    names |= {"string": "TEXT", "array": "TEXT", "object": "TEXT"}
    found = {names.get(k.get("type", ""), "") for k in kinds if k.get("type") != "null"}
    return found.pop() if len(found) == 1 else ""


def _conditions(field: str, kinds: Iterable[Mapping[str, Any]]) -> list[str]:
    """The rules that SQL can express exactly. All of them accept an empty value."""
    filled = [kind for kind in kinds if kind.get("type") != "null"]
    if len(filled) != 1:  # each kind has rules of its own
        return []
    (kind,) = filled
    result = []
    values = kind.get("enum", [kind["const"]] if "const" in kind else [])
    if values:
        # With NULL in the list, SQLite would accept every value
        shown = ", ".join(_literal(_value(value)) for value in values if value is not None)
        result.append(f"{_name(field)} IN ({shown})")
    if kind.get("type") in ("integer", "number"):
        limits = {"minimum": ">=", "exclusiveMinimum": ">"}
        limits |= {"maximum": "<=", "exclusiveMaximum": "<"}
        result += [f"{_name(field)} {sign} {kind[k]!r}" for k, sign in limits.items() if k in kind]
    return result


def _literal(value: str | float) -> str:
    if isinstance(value, str):
        return "'" + value.replace("'", "''") + "'"
    return repr(int(value) if isinstance(value, bool) else value)


def _value(value: Any) -> Any:
    return json.dumps(value, ensure_ascii=False) if isinstance(value, (list, dict)) else value


def _name(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'
