"""Files in another Git repository, which are read and never changed."""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import time
from contextlib import suppress
from dataclasses import KW_ONLY, dataclass
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING

from fiche._errors import FicheError
from fiche._paths import downloads

if TYPE_CHECKING:
    from collections.abc import Iterable

COMMIT = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
# What people put around the name of a repository: https://, a login, and .git
ADDRESS = re.compile(r"(?:\w+://)?(?:[^@/]+@)?(.*?)(?:\.git)?/*")
LOGIN = re.compile(r"(?<=://)[^@/]+@")
UNUSED = 30 * 24 * 60 * 60  # seconds
# A Git hook sets these to the repository that it runs for, and Git would use that one
OWN_REPOSITORY = (
    "GIT_COMMON_DIR",
    "GIT_DIR",
    "GIT_INDEX_FILE",
    "GIT_OBJECT_DIRECTORY",
    "GIT_PREFIX",
    "GIT_WORK_TREE",
)
SETTINGS = (
    # A link in the other repository could point to any file on this computer
    "core.symlinks=false",
    # Hooks are for the repositories that someone works in
    f"core.hooksPath={os.devnull}",
)


class RemoteError(FicheError):
    """Raised when the files of another repository can't be read."""


@dataclass(frozen=True)
class Git:
    """A folder in another Git repository, to use in place of a folder of your own.

    other = store.at(Git("https://github.com/someone/blog", "data"))

    It has the latest files of the repository, or of a `branch`. With a `tag` or a `rev`, which is
    the full ID of a commit, it always has the same files.

    A program looks for the latest files once, when it first needs them. They are kept on this
    computer, so that the same commit is never downloaded twice.
    """

    url: str
    folder: str = "."
    _: KW_ONLY
    branch: str | None = None
    tag: str | None = None
    rev: str | None = None

    def __post_init__(self) -> None:
        if len([v for v in (self.branch, self.tag, self.rev) if v is not None]) > 1:
            raise TypeError("choose one of branch, tag and rev")
        if self.rev is not None and not COMMIT.fullmatch(self.rev):
            raise ValueError(f"rev takes the full ID of a commit, not {self.rev!r}")

    def __str__(self) -> str:
        return LOGIN.sub("", self.url)

    @cached_property
    def path(self) -> Path:
        """Where the files are on this computer. Downloads them if they aren't there yet."""
        version = self.tag or self.rev or self._latest()
        identity = f"{self._address}\n{version}\n{self.folder}"
        kept = downloads() / hashlib.sha256(identity.encode()).hexdigest()[:16]
        if kept.exists():
            os.utime(kept)
        else:
            self._download(version, kept)
        # Messages show the rest of the path, so it says where the files come from
        return kept / self._name(version) / self.folder

    @property
    def _address(self) -> str:
        """The address, which for a folder on this computer doesn't depend on where we are."""
        path = Path(self.url)
        return str(path.resolve()) if path.is_dir() else self.url

    def _name(self, version: str) -> Path:
        if Path(self.url).is_dir():
            # Its whole path, below the path of the cache, would be too long for Windows
            name = Path(self._address).name.removesuffix(".git")
        else:
            address = ADDRESS.fullmatch(self.url)
            assert address is not None  # every part of the pattern is optional
            # A colon is for git@github.com:someone/blog, and is not allowed in names on Windows
            parts = re.split(r"[:/\\]+", address[1])
            name = "/".join(part for part in parts if part not in ("", ".", ".."))
        short = version[:7] if COMMIT.fullmatch(version) else version.replace("/", "-")
        return Path(f"{name}@{short}")

    def _latest(self) -> str:
        """The ID of the latest commit."""
        ref = f"refs/heads/{self.branch}" if self.branch else "HEAD"
        found = self._run(["ls-remote", "--", self._address, ref])
        if not found:
            what = f"branch {self.branch}" if self.branch else "commits"
            raise RemoteError(f"{self} has no {what}")
        return found.split()[0]

    def _download(self, version: str, kept: Path) -> None:
        """Get only the files that are needed, without their history."""
        ref = f"refs/tags/{self.tag}" if self.tag else version
        downloads().mkdir(parents=True, exist_ok=True)
        _remove_unused(downloads())
        with tempfile.TemporaryDirectory(dir=downloads()) as temporary:
            repository, files = Path(temporary) / "git", Path(temporary) / "files"
            top = files / self._name(version)
            top.mkdir(parents=True)
            inside = [f"--git-dir={repository}", f"--work-tree={top}", "--literal-pathspecs"]
            self._run(["init", "--quiet", "--bare", "--template=", str(repository)])
            self._run([*inside, "remote", "add", "origin", self._address])
            # Without the contents of files. The checkout gets those that it writes.
            self._run(
                [*inside, "fetch", "--quiet", "--depth=1", "--filter=blob:none", "origin", ref]
            )
            self._run([*inside, "checkout", "--quiet", "FETCH_HEAD", "--", self.folder])
            # In one step, so that nobody ever finds half of the files. Another program can have
            # done the same meanwhile.
            if not kept.exists():
                files.rename(kept)

    def _run(self, args: Iterable[str]) -> str:
        settings = [word for setting in SETTINGS for word in ("-c", setting)]
        done = subprocess.run(
            ["git", *settings, *args],
            env={k: v for k, v in os.environ.items() if k not in OWN_REPOSITORY},
            capture_output=True,
            check=False,
        )
        if done.returncode:
            reason = done.stderr.decode("utf-8", errors="replace").strip()
            # Git repeats the address, and a login in it must not end up in the log of a CI job
            reason = reason.replace(self._address, LOGIN.sub("", self._address))
            raise RemoteError(f"can't read {self}: {reason}")
        return done.stdout.decode("utf-8", errors="replace")


def _remove_unused(folder: Path) -> None:
    """Old commits are of no use once there is a newer one, but another project can need them."""
    for kept in folder.iterdir():
        # Another program can remove it at the same time
        with suppress(FileNotFoundError):
            if time.time() - kept.stat().st_mtime > UNUSED:
                shutil.rmtree(kept, ignore_errors=True)
