"""The internal detection record. It carries the matched positions and, for dates and ages, the parsed value; it is never serialised."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

# Higher wins when two hits cover the same characters. FAMILY and the guard's keep spans are lowest: they never block a redaction.
CLASS_PRIORITY = {"ID": 90, "CONTACT": 85, "URL_IP": 80, "DATE": 75, "AGE": 70, "PLACE": 60, "ORG": 55, "NAME": 50, "UNRESOLVED": 30, "FAMILY": 10}


@dataclass(frozen=True)
class Hit:
    """One detection in one text: half-open character offsets (Unicode code points), class, detector, action and the rule that fired."""

    start: int
    end: int
    cls: str
    detector: str  # "rule" or "dict"
    action: str  # replace | offset | band | review | keep
    rule: str
    value: Optional[Any] = None  # a datetime.date, a (kind, number) pair or an age in years; never leaves the detection step

    @property
    def length(self) -> int:
        return self.end - self.start

    @property
    def is_keep(self) -> bool:
        return self.action == "keep"
