"""Refusals. A report is refused, never half built: `Report not assembled: ...` under a code `S17-REFUSE-*` (S17 section 5).

A message names a place (a JSON pointer, a stage, an id) and the rule. It never repeats a value that came from a free-text field.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Refusal:
    """One reason a report was not assembled or a stored report fails a check."""

    code: str
    message: str
    pointer: str = ""

    def as_text(self) -> str:
        """One line: code, message and pointer."""
        return f"{self.code}: {self.message}" + (f" [{self.pointer}]" if self.pointer else "")


def refusal(code: str, message: str, pointer: str = "") -> Refusal:
    """Build a refusal with the fixed prefix `Report not assembled:` and the code `S17-REFUSE-<code>`."""
    return Refusal(f"S17-REFUSE-{code}", f"Report not assembled: {message}", pointer)


class ReportRefused(Exception):
    """Raised by `build_report` when assembly stops. `refusals` lists every reason found (the first is the headline)."""

    def __init__(self, refusals: "list[Refusal] | tuple[Refusal, ...]") -> None:
        self.refusals = tuple(refusals)
        first = self.refusals[0].as_text() if self.refusals else "report refused"
        super().__init__(first if len(self.refusals) <= 1 else f"{first} (and {len(self.refusals) - 1} more)")

    @property
    def codes(self) -> list[str]:
        """The codes without the `S17-REFUSE-` prefix, in order."""
        return [r.code.replace("S17-REFUSE-", "") for r in self.refusals]
