"""Find the stores that a command works on, in the user's own Python file."""

from __future__ import annotations

import importlib.util
import sys
import tomllib
import traceback
from pathlib import Path
from typing import TYPE_CHECKING

from fiche._collection import Collection
from fiche._paths import near
from fiche._record import Record
from fiche._store import Store

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping


def configured_store() -> str:
    config = Path("pyproject.toml")
    settings = tomllib.loads(config.read_text(encoding="utf-8")) if config.exists() else {}
    path = settings.get("tool", {}).get("fiche", {}).get("store")
    if not isinstance(path, str):
        # The same error as for a file that isn't there
        # ruff: ignore[type-check-without-type-error]
        raise ValueError(
            'pass --store FILE.py, or add this to pyproject.toml:\n[tool.fiche]\nstore = "FILE.py"'
        )
    return path


def split(store: str) -> tuple[Path, str | None]:
    """The file, and the name of a store in it: "data.py:dev" is dev in data.py."""
    file, colon, name = store.rpartition(":")
    # The colon in C:\data.py is part of the path
    return (Path(file), name) if colon and name.isidentifier() else (Path(store), None)


def which(path: Path, stores: Iterable[str]) -> str:
    names = list(stores)
    file = path.as_posix()
    return f"{file} has {' and '.join(names)}, choose one with --store {file}:{names[0]}"


def load_stores(path: Path, chosen: str | None) -> dict[str, Store]:
    """Run a Python file and return its stores by name, or only the chosen one.

    Without any, there is one made of the file's collections.
    """
    spec = importlib.util.spec_from_file_location(path.stem, path)
    if spec is None or spec.loader is None or not path.is_file():
        raise ValueError(f"{path.as_posix()} is not a Python file")
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(path.resolve().parent))
    sys.modules[path.stem] = module
    sys.dont_write_bytecode = True  # checking shouldn't add files next to the data
    try:
        spec.loader.exec_module(module)
    except Exception as error:
        raise ValueError(_load_error(path, error)) from error

    loose = {k: v for k, v in vars(module).items() if isinstance(v, Collection)}
    stores = {k: v for k, v in vars(module).items() if isinstance(v, Store)}
    if chosen is not None and chosen not in stores:
        raise ValueError(f"{path.as_posix()} has no Store called {chosen}")
    if not stores:
        if not loose:
            raise ValueError(f"{path.as_posix()} defines no Store or Collection")
        return {"store": Store(**{k.lower(): v for k, v in loose.items()})}
    every = [c for store in stores.values() for c in store.collections.values()]
    for name, collection in loose.items():
        if not any(collection is c for c in every):
            raise ValueError(
                f"{path.as_posix()}: {name} is not in the Store, so it would not be checked"
            )
    models = [c.model for c in every]
    for name, value in vars(module).items():
        # A class that others extend is a base, and one from elsewhere can be there for its type
        if (
            isinstance(value, type)
            and issubclass(value, Record)
            and value.__module__ == module.__name__
            and not any(issubclass(model, value) for model in models)
        ):
            raise ValueError(
                f"{path.as_posix()}: {name} is not in a Store, so it would not be checked. "
                "Register it, or extend BaseModel if it's only a part of a record."
            )
    if chosen is not None:
        return {chosen: stores[chosen]}
    # A store with two names is still one store
    return {k: v for k, v in stores.items() if k == _first_name(stores, v)}


def _first_name(stores: Mapping[str, Store], store: Store) -> str:
    return next(name for name, other in stores.items() if other is store)


def _load_error(path: Path, error: Exception) -> str:
    """What went wrong in the user's own code, and where, without a traceback."""
    file, line = path, None
    folder = path.resolve().parent
    for frame, number in traceback.walk_tb(error.__traceback__):
        source = Path(frame.f_code.co_filename).resolve()
        ours = source.is_relative_to(Path(__file__).resolve().parent)
        if source.is_relative_to(folder) and "site-packages" not in source.parts and not ours:
            file, line = source, number
    text = str(error)
    if isinstance(error, SyntaxError) and error.filename:
        file, line, text = Path(error.filename), error.lineno, error.msg
    elif not isinstance(error, (ImportError, NameError, TypeError, ValueError)):
        text = f"{type(error).__name__}: {text}"
    if isinstance(error, ModuleNotFoundError):
        text += (
            "\nInstall it in the same environment as fiche. "
            "With uv, use `uv run fiche`, and not `uvx fiche`."
        )
    return f"{near(file)}{f', line {line}' if line else ''}: {text}"
