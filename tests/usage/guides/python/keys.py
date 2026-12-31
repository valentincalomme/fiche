from pydantic import SecretStr

from fiche import Record, Store

store = Store("data")


@store.collection("keys.yaml", key="id")
class ApiKey(Record):
    id: str
    token: SecretStr
