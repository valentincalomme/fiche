"""An export hides secret values, and says so."""

import json
from pathlib import Path

import pytest

from fiche.__main__ import main

MODELS = """
from pydantic import BaseModel, SecretStr, field_serializer
from fiche import Record, Store

store = Store(".")

class Login(BaseModel):
    user: str
    password: SecretStr

@store.collection("keys.yaml")
class Key(Record):
    id: str
    token: SecretStr | None = None
    logins: list[Login] = []
    by_name: dict[str, SecretStr] = {}

@store.collection("open.yaml")
class Open(Record):
    token: SecretStr

    @field_serializer("token", when_used="json")
    def real(self, token: SecretStr) -> str:
        return token.get_secret_value()
"""


@pytest.fixture
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    (tmp_path / "models.py").write_text(MODELS)
    (tmp_path / "pyproject.toml").write_text('[tool.fiche]\nstore = "models.py"\n')
    (tmp_path / "keys.yaml").write_text("- {id: a}\n- {id: b, token: sesame}\n")
    (tmp_path / "open.yaml").write_text("- {token: public}\n")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_an_export_names_the_hidden_field(folder: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["export", "out"]) == 0
    assert capsys.readouterr().out == (
        "out/keys.json: 2 records\nout/open.json: 1 record\nkeys: token is hidden\n"
    )
    assert json.loads((folder / "out/keys.json").read_text())[1]["token"] == "**********"


def test_a_database_names_the_hidden_field(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["sqlite", "out.db"]) == 0
    assert capsys.readouterr().out == "out.db: keys (2), open (1)\nkeys: token is hidden\n"


def test_secrets_inside_other_values_count_too(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (folder / "keys.yaml").write_text(
        "- {id: a, logins: [{user: ann, password: sesame}], by_name: {door: sesame}}\n"
    )
    assert main(["export", "out"]) == 0
    assert "keys: logins, by_name are hidden\n" in capsys.readouterr().out


@pytest.mark.parametrize(
    "records",
    [
        pytest.param("- {id: a}\n", id="no value"),
        pytest.param("- {id: a, token: ''}\n", id="empty value"),
    ],
)
def test_nothing_is_said_when_nothing_is_hidden(
    folder: Path, capsys: pytest.CaptureFixture[str], records: str
) -> None:
    (folder / "keys.yaml").write_text(records)
    assert main(["export", "out"]) == 0
    assert "hidden" not in capsys.readouterr().out
