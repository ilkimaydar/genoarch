"""Errors of the package. Messages hold rule ids and field names, never the value that was refused."""

from __future__ import annotations


class CasebookError(Exception):
    """Base class of every error raised by this package."""


class RuleViolation(CasebookError, ValueError):
    """A refused input or operation. `rule_id` names the rule; `path` names the place; the offending value is never echoed.

    It is also a `ValueError`, so a pydantic validator that raises it turns into a `ValidationError` that keeps the rule id in its message.
    """

    def __init__(self, rule_id: str, message: str, path: str = "") -> None:
        self.rule_id = rule_id
        self.path = path
        super().__init__(f"{rule_id}: {message}" + (f" (at {path})" if path else ""))


class LedgerRefused(RuleViolation):
    """The ledger refused an append (unknown hypothesis, future event date, broken supersedes link, read-only chain)."""


class ChainBroken(CasebookError):
    """The hash chain of a ledger does not verify; the ledger is read-only until the problem is understood (spec section 7)."""
