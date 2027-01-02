"""Give VS Code autocomplete and linting for a collection's files."""

from __future__ import annotations

import json
import os
import re
import tomllib
from itertools import starmap
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any

from fiche._errors import FicheError
from fiche._files import find_format, format_of
from fiche._formats.base import FORMATS

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from fiche._collection import Collection

SCHEMAS = ".vscode/schemas"


class EditorError(FicheError):
    pass


def plan_editor_files(
    collections: Mapping[str, Collection[Any]], workspace: Path
) -> tuple[dict[Path, str], list[str]]:
    """Work out a schema per collection, and the settings that point the workspace at them.

    Returns the text of each file that has to change, and one line per collection saying what
    is set up.
    """
    json_schemas: list[dict[str, Any]] = []
    yaml_schemas: dict[str, list[str]] = {}
    toml_schemas: list[tuple[str, list[str]]] = []
    schemas: dict[str, dict[str, Any]] = {}
    report: list[str] = []

    for name, collection in collections.items():
        if collection.is_remote:
            report.append(f"{name}: skipped, its files are in another repository")
            continue
        root = Path(os.path.relpath(collection.root, workspace)).as_posix()
        if root.startswith(".."):
            raise EditorError(
                f"{name}: {collection.root.as_posix()} is outside {workspace.as_posix()}"
            )
        globs = _globs((PurePosixPath(root) / collection.pattern).as_posix())
        path = f"{SCHEMAS}/{name}.json"
        if not globs:
            report.append(f"{name}: skipped, only JSON, YAML and TOML files get editor support")
            continue
        schemas[path] = file_schema(collection)
        json_globs = [f"/{glob}" for glob, kind in globs.items() if kind == "json"]
        if json_globs:
            json_schemas.append({"fileMatch": json_globs, "url": f"./{path}"})
        yaml_globs = [glob for glob, kind in globs.items() if kind == "yaml"]
        if yaml_globs:
            yaml_schemas[path] = yaml_globs
        toml_globs = [glob for glob, kind in globs.items() if kind == "toml"]
        if toml_globs:
            toml_schemas.append((path, toml_globs))
        report.append(f"{name}: {', '.join(globs)}")

    settings_path = workspace / ".vscode" / "settings.json"
    files = {workspace / path: schema for path, schema in schemas.items()}
    files[settings_path] = _merged_settings(settings_path, json_schemas, yaml_schemas)
    planned = {
        path: json.dumps(data, indent=2, ensure_ascii=False) + "\n"
        for path, data in files.items()
        if not _holds(path, data)
    }
    tombi_path = workspace / "tombi.toml"
    tombi = _tombi_config(tombi_path, toml_schemas)
    if tombi is not None:
        planned[tombi_path] = tombi
    return planned, report


def write_editor_files(files: Mapping[Path, str]) -> None:
    for path, text in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def file_schema(collection: Collection[Any]) -> dict[str, Any]:
    """JSON Schema for a whole file: a record or a list of them, under `at` if set."""
    record = collection.model.model_json_schema()
    definitions = record.pop("$defs", {})
    # A recursive model is already a reference into its own definitions.
    if "$ref" not in record:
        definitions = {**definitions, "Record": record}
        record = {"$ref": "#/$defs/Record"}
    # if/then rather than anyOf, so that errors are about one shape and not both.
    content: dict[str, Any] = {
        "if": {"type": "array"},
        "then": {"items": record},
        "else": record,
    }
    if collection.at is not None:
        content = {
            "type": "object",
            "properties": {collection.at: content},
            "required": [collection.at],
            "additionalProperties": True,
        }
    return {**content, "$defs": definitions}


def _globs(pattern: str) -> dict[str, str]:
    """Patterns for the files that an editor can check, each with the kind of its support."""
    found = find_format(PurePosixPath(pattern))
    if found is not None and found.schemas:
        return {pattern: found.schemas}
    if pattern.endswith("/*"):
        each = ((suffix, format_of(PurePosixPath(f"a{suffix}"))) for suffix in FORMATS)
        kinds = sorted((one.schemas, suffix) for suffix, one in each if one.schemas)
        return {pattern + suffix: kind for kind, suffix in kinds}
    return {}


def _merged_settings(
    path: Path, json_schemas: Sequence[Mapping[str, Any]], yaml_schemas: Mapping[str, Sequence[str]]
) -> dict[str, Any]:
    """Current settings, with the entries from an earlier run replaced and the rest kept."""
    settings: dict[str, Any] = {}
    if path.exists():
        try:
            current = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            current = None
        if isinstance(current, dict):
            settings = current
        else:
            wanted = {"json.schemas": json_schemas, "yaml.schemas": yaml_schemas}
            raise EditorError(
                f"{path.as_posix()} has comments or isn't plain JSON, so it was left alone. "
                f"Add this to it yourself:\n{json.dumps(wanted, indent=2)}"
            )
    others = [
        s
        for s in settings.get("json.schemas", [])
        if not str(s.get("url", "")).startswith(f"./{SCHEMAS}/")
    ]
    other_yaml = {
        k: v for k, v in settings.get("yaml.schemas", {}).items() if not k.startswith(f"{SCHEMAS}/")
    }
    for name, value in (
        ("json.schemas", [*others, *json_schemas]),
        ("yaml.schemas", {**other_yaml, **yaml_schemas}),
    ):
        if value:
            settings[name] = value
        else:
            settings.pop(name, None)
    return settings


def _tombi_config(path: Path, schemas: Sequence[tuple[str, Sequence[str]]]) -> str | None:
    """New contents for tombi.toml, or None if it needs no change."""
    current = path.read_text(encoding="utf-8") if path.exists() else ""
    missing = dict(schemas)

    def update(match: re.Match[str]) -> str:
        """An entry from an earlier run, with the current files, or nothing if it's not needed."""
        name = json.loads(match["path"])
        return match["start"] + _tombi_entry(name, missing.pop(name)) if name in missing else ""

    kept = re.sub(
        rf'(?P<start>\n?)\[\[schemas\]\]\npath = (?P<path>"{re.escape(SCHEMAS)}/[^\n]*")\n'
        r"include = [^\n]*\n",
        update,
        current,
    )
    result = "\n".join([kept] * bool(kept) + list(starmap(_tombi_entry, missing.items())))
    if result == current:
        return None
    # The entries may have been edited, so make sure that this only changes what it should.
    wanted = tomllib.loads(current)
    others = [s for s in wanted.pop("schemas", []) if not _is_own(s)]
    found = tomllib.loads(result)
    entries = found.pop("schemas", [])
    own = [(s["path"], s.get("include")) for s in entries if _is_own(s)]
    if (
        found != wanted
        or [s for s in entries if not _is_own(s)] != others
        or (sorted(own) != sorted(schemas))
    ):
        raise EditorError(
            f"{path.as_posix()} has an entry under {SCHEMAS} that was edited, remove it first"
        )
    return result


def _tombi_entry(path: str, include: Sequence[str]) -> str:
    return f"[[schemas]]\npath = {json.dumps(path)}\ninclude = {json.dumps(include)}\n"


def _is_own(schema: Mapping[str, Any]) -> bool:
    return str(schema.get("path", "")).startswith(f"{SCHEMAS}/")


def _holds(path: Path, data: Any) -> bool:
    """Whether a file has this data. Its layout doesn't matter, since a formatter may change it."""
    try:
        return bool(json.loads(path.read_text(encoding="utf-8")) == data)
    except (FileNotFoundError, ValueError):
        return False
