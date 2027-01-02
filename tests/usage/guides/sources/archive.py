from dataclasses import dataclass
from pathlib import Path
from zipfile import ZipFile

from fiche import Record, Remote, Store


@dataclass(frozen=True)
class Backup(Remote):
    folder: Path

    @property
    def identity(self) -> str:
        return str(self.folder.resolve())

    def version(self) -> str:
        return max(file.stem for file in self.folder.glob("*.zip"))

    def name(self, version: str) -> str:
        return f"backup of {version}"

    def download(self, version: str, folder: Path) -> None:
        with ZipFile(self.folder / f"{version}.zip") as archive:
            archive.extractall(folder)


store = Store(Backup(Path("backups")))


@store.collection("books.yaml")
class Book(Record):
    title: str
    price: float
