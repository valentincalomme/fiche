"""How to reach the address of a file."""

from __future__ import annotations

from abc import ABC, abstractmethod


class Connector(ABC):
    """Gets the content of an address, and knows the protocol and how to log in.

    Http is the one that File uses. For another protocol, or another way to log in, extend this
    class. One connector can serve any number of files.
    """

    @abstractmethod
    def read(self, address: str) -> bytes:
        """The content at this address. Raise an OSError that says what is wrong if that fails.

        Messages show that error, so leave passwords out of it.
        """
