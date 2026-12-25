"""Small helpers shared by the modules: the synthetic marker rule, contig and build labels, and byte-stable JSON for golden files."""

from __future__ import annotations

import json
from typing import Any

from .assumptions import SYNTHETIC_NOTICE

SYNTHETIC_TAG = "SYNTHETIC"

# SB1 conflict SB1-C20 and IFC04 theme TH05: CHM13, T2T_CHM13 and T2T-CHM13 are one build; the schema spelling wins (IFC04 recommended default).
_BUILD_ALIASES = {"GRCh37": "GRCh37", "GRCh38": "GRCh38", "T2T_CHM13": "T2T_CHM13", "T2T-CHM13": "T2T_CHM13", "CHM13": "T2T_CHM13", "UNKNOWN": "UNKNOWN"}


class IngestError(Exception):
    """A source or an input could not be used. `code` is a fixed code; the message never holds a line of the input."""

    def __init__(self, code: str, text: str = "") -> None:
        super().__init__(f"{code}: {text}" if text else code)
        self.code = code
        self.text = text


def has_marker(text: str) -> bool:
    """True when one of the first three lines carries the word SYNTHETIC (this release reads synthetic inputs only, like genoarch_variants)."""
    return any(SYNTHETIC_TAG in line for line in text.splitlines()[:3])


def require_marker(text: str) -> None:
    if not has_marker(text):
        raise IngestError("NOT_MARKED_SYNTHETIC", "this release reads inputs that say SYNTHETIC in their first lines")


def norm_contig(name: str) -> str:
    """`chr` prefix dropped, M and MT read as one contig, so `chrSYN1` and `SYN1` are the same contig."""
    bare = name.strip()
    if bare.lower().startswith("chr"):
        bare = bare[3:]
    return "M" if bare.upper() in ("M", "MT") else bare


def normalise_build_label(text: str) -> str:
    """The schema spelling of a build label; anything not listed is UNKNOWN (never guessed)."""
    return _BUILD_ALIASES.get(text.strip(), "UNKNOWN")


_S02_LABEL = {"GRCh37": "GRCh37", "GRCh38": "GRCh38", "T2T_CHM13": "CHM13"}


def s02_build_label(label: str) -> str:
    """The spelling `genoarch_variants.Declared(build=...)` accepts (`CHM13`; VER11-015 records that it refuses `T2T_CHM13`). Raises for an unknown label."""
    try:
        return _S02_LABEL[normalise_build_label(label)]
    except KeyError:
        raise IngestError("BUILD_UNKNOWN", "a build label must be GRCh37, GRCh38 or T2T_CHM13") from None


def dump(obj: Any) -> str:
    """Byte-stable JSON for golden files: sorted keys, one space of indent, ASCII only, trailing newline."""
    return json.dumps(obj, sort_keys=True, indent=1, ensure_ascii=True) + "\n"


def with_notice(obj: dict[str, Any]) -> dict[str, Any]:
    """A JSON example carries `synthetic_notice` at its top level (R13 brief item 7)."""
    return {"synthetic_notice": SYNTHETIC_NOTICE, **obj}


__all__ = ["SYNTHETIC_TAG", "IngestError", "dump", "has_marker", "norm_contig", "normalise_build_label", "require_marker", "s02_build_label", "with_notice"]
