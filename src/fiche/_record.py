"""The base class for models."""

from pydantic import BaseModel, ConfigDict


class Record(BaseModel):
    """A Pydantic model for the records in your files. Register it on a Store.

    It differs from a BaseModel in two ways. An unknown field is an error, because in a file it's
    nearly always a typo. Use `extra="ignore"` as a class argument to allow it. And the commands
    report a Record that you forgot to register. A Store takes any other BaseModel too.
    """

    model_config = ConfigDict(extra="forbid")
