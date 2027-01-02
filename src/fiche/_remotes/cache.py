"""Keeps files from somewhere else on this computer."""

from __future__ import annotations

import hashlib
import os
import shutil
import tempfile
import time
from contextlib import suppress
from pathlib import Path
from typing import TYPE_CHECKING

from fiche._paths import downloads

if TYPE_CHECKING:
    from datetime import timedelta

    from fiche._remotes.base import Remote

UNUSED = 30 * 24 * 60 * 60  # seconds


def keep(remote: Remote) -> Path:
    """The folder with the files of a remote, which are downloaded only if they aren't there."""
    downloads().mkdir(parents=True, exist_ok=True)
    identity = f"{type(remote).__name__}\n{remote.identity}"
    # Says which version was the latest. Its date says when that was.
    note = downloads() / f"{_hash(identity)}.txt"
    version = _recent(note, remote.max_age)
    if version is None or not _place(identity, version).exists():
        version = remote.version()
        if remote.max_age is not None:
            note.write_text(version, encoding="utf-8")
    kept = _place(identity, version)
    if kept.exists():
        os.utime(kept)
    else:
        _remove_unused(downloads())
        with tempfile.TemporaryDirectory(dir=downloads()) as temporary:
            files = Path(temporary) / "files"
            folder = files / remote.name(version)
            folder.mkdir(parents=True)
            remote.download(version, folder)
            # In one step, so that nobody ever finds half of the files. Another program can have
            # done the same meanwhile.
            if not kept.exists():
                files.rename(kept)
    # Messages show this path without its start, so it says where the files come from
    return kept / remote.name(version)


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _place(identity: str, version: str) -> Path:
    return downloads() / _hash(f"{identity}\n{version}")


def _recent(note: Path, max_age: timedelta | None) -> str | None:
    """The version that was the latest not too long ago."""
    if max_age is None or not note.exists():
        return None
    age = time.time() - note.stat().st_mtime
    return note.read_text(encoding="utf-8") if age < max_age.total_seconds() else None


def _remove_unused(folder: Path) -> None:
    """Old versions are of no use once there is a newer one, but another project can need them."""
    for kept in folder.iterdir():
        # Another program can remove it at the same time
        with suppress(FileNotFoundError):
            if time.time() - kept.stat().st_mtime > UNUSED:
                if kept.is_dir():
                    shutil.rmtree(kept, ignore_errors=True)
                else:
                    kept.unlink()
