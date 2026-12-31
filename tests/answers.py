"""Answers questions in the terminal, as a person would."""

import sys

import pytest


def answer(monkeypatch: pytest.MonkeyPatch, *answers: str) -> list[str]:
    """Give these answers one by one, and return those that are left. Then the input ends."""
    left = list(answers)

    def fake(prompt: str = "") -> str:
        if not left:
            raise EOFError
        return left.pop(0)

    monkeypatch.setattr("builtins.input", fake)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    return left
