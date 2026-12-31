"""The base class for models."""

from pydantic import BaseModel


class Record(BaseModel):
    """A Pydantic model for the records in your files. Register it on a Store.

    It does what a BaseModel does, and a Store takes any BaseModel. The difference is what it
    says: this class is about records in files. So the commands can report one that you forgot
    to register.
    """
