"""The text screen for notes: an adapter over `genoarch_privacy.assess` (SL08 4.2: text passes SF3 `assess` before it is saved).

A note body is stored only in the form `assess` returns (identifiers replaced by placeholders). When `assess` abstains the note is not saved: it stays
on the device, which is the caller's side of the line. `screen_from_assess` builds the callable; any other callable of the same shape can be injected
(the tests inject a stand-in so they do not depend on the privacy package's data files).

The privacy report is a heuristic: it is not de-identification, it is not an expert determination, and it finds only what `genoarch_privacy` documents
that it finds. Nothing here changes that.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Optional

__all__ = ["NoteScreen", "ScreenResult", "screen_from_assess"]


@dataclass(frozen=True)
class ScreenResult:
    """`ok` with the text to store, or a refusal with a code (the text is None)."""

    ok: bool
    text: Optional[str]
    code: str


NoteScreen = Callable[[str], ScreenResult]


def screen_from_assess(
    *, case_id: str, gov: Mapping[str, Any], as_of: str, dest: Optional[Mapping[str, Any]] = None, corpus: Any = None, context: Any = None
) -> NoteScreen:
    """A `NoteScreen` that runs one note body through `genoarch_privacy.assess` and keeps the redacted text.

    `gov` is the F1 projection `assess` asks for (see the privacy README); `dest` defaults to the device itself (step E0, payload text).
    """
    from genoarch_privacy import assess

    target = dict(dest) if dest is not None else {"step": "E0", "payload": "text"}

    def screen(text: str) -> ScreenResult:
        request = {"case_id": case_id, "texts": [{"id": "note_1", "lang": "en", "text": text}], "dest": target, "gov": dict(gov), "as_of": as_of}
        report = assess(request, corpus=corpus, context=context)
        if report.verdict == "abstain" or not report.redacted:
            code = report.abstain.code if report.abstain is not None else "PRIV_BLOCKED"
            return ScreenResult(False, None, str(code))
        return ScreenResult(True, report.redacted[0].text, "OK")

    return screen
