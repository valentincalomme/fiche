"""Write records to a SQLite database, to query them with SQL.

The files stay the source. The database is rebuilt from them, and changes to it are lost.
"""

from __future__ import annotations

import json
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fiche._store import field_ref, target_name

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from fiche._collection import Collection, Records

# Marks databases made here, so that no other database is ever replaced.
APPLICATION_ID = 0x46494348  # "FICH"


class SqliteError(Exception):
    pass


def write_database(
    collections: Mapping[str, Collection[Any]],
    records: Mapping[str, Records[Any]],
    path: Path,
    with_source: bool,
) -> None:
    if path.exists() and not _is_ours(path):
        raise SqliteError(
            f"{path.as_posix()} exists and was not made by this command, so it was left alone"
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        new = Path(folder) / "new.db"
        try:
            with closing(sqlite3.connect(new)) as database:
                database.execute(f"PRAGMA application_id = {APPLICATION_ID}")
                for name, collection in collections.items():
                    _create(database, collections, name, collection, with_source)
                for name, collection in collections.items():
                    _fill(database, collections, name, collection, records[name], with_source)
                database.commit()
                broken = database.execute("PRAGMA foreign_key_check").fetchone()
        except (sqlite3.Error, OverflowError) as error:
            raise SqliteError(f"can't write the database: {error}") from error
        if broken:
            raise SqliteError(f"table {broken[0]} refers to a missing row in {broken[2]}")
        Path(new).replace(path)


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
    parts = []
    for field in collection.model.model_fields:
        column = f"{_name(field)} {_column_type(schema['properties'][field], schema)}".rstrip()
        parts.append(column + (" PRIMARY KEY" if field == collection.key else ""))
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


def _column_type(schema: Mapping[str, Any], root: Mapping[str, Any]) -> str:
    """A column type, or none if the field can hold several kinds of values."""
    if "$ref" in schema:
        return _column_type(root["$defs"][schema["$ref"].rsplit("/", 1)[1]], root)
    if "anyOf" in schema:
        kinds = {_column_type(s, root) for s in schema["anyOf"] if s.get("type") != "null"}
        return kinds.pop() if len(kinds) == 1 else ""
    names = {"integer": "INTEGER", "boolean": "INTEGER", "number": "REAL"}
    names |= {"string": "TEXT", "array": "TEXT", "object": "TEXT"}
    return names.get(schema.get("type", ""), "")


def _value(value: Any) -> Any:
    return json.dumps(value, ensure_ascii=False) if isinstance(value, (list, dict)) else value


def _name(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'
