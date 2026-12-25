"""Errors the dossier pipeline raises. Each carries a stable code, a rule id and a JSON pointer, and never the value that was refused."""

from __future__ import annotations

from typing import Optional, Sequence


class DossierError(Exception):
    """Base class: `code` names the guard, `rule` the rule, `pointer` the place in the input or dossier."""

    code = "DOSSIER"
    exit_code = 1

    def __init__(self, rule: str, pointer: str, message: str, section: Optional[str] = None) -> None:
        self.rule = rule
        self.pointer = pointer
        self.section = section
        self.message = message
        super().__init__(f"Dossier not rendered ({self.code} {rule}) at {pointer or '/'}: {message}")


class InputError(DossierError):
    """The input is not valid for schema genoarch.dossier.input/1."""

    code = "INPUT"
    exit_code = 3


class PiiRefusal(DossierError):
    """A field looks like personal data. The message names the place and the class, never the value."""

    code = "PII"
    exit_code = 4


class WordingFailure(DossierError):
    """A section breaks a wording rule or lacks its required limits sentence."""

    code = "WORDING"
    exit_code = 5

    def __init__(self, rule: str, pointer: str, message: str, section: Optional[str] = None, others: Sequence["WordingFailure"] = ()) -> None:
        self.others = tuple(others)
        super().__init__(rule, pointer, message, section)


class NumbersFailure(DossierError):
    """A number in prose is not a field of the input."""

    code = "NUMBERS"
    exit_code = 6
