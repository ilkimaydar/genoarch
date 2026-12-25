"""SF6 4.4 saved analysis profiles (task F6-09, G03-016): a versioned object that is hashed into the run record.

A profile names the stages, their settings and an optional credit ceiling. Saving the same content again returns the same version; changed content makes a new
version; old versions stay (append-only). A profile never holds case content, a variant, a user id or a key: such fields are refused (a bring-your-own key is
given per
call, SF6 section 2, never stored). The hash covers name, version, stages, settings and ceiling in canonical JSON (IFC04 TH11) and goes into
`RunRequest.profile_hash`.
Cohort batch (U01-003) is out of scope, as SF6 says.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Optional

from genoarch_interop import is_canonical_key

from ._common import Issue, doc_digest

_FORBIDDEN_NAME = re.compile(r"(key|token|secret|password|credential|user|account|variant|genotype|hgvs|case|patient|email)", re.IGNORECASE)
PROFILE_CODES = (
    "PROFILE_NAME_INVALID",
    "PROFILE_STAGES_INVALID",
    "PROFILE_STAGE_UNKNOWN",
    "PROFILE_FIELD_FORBIDDEN",
    "PROFILE_VALUE_FORBIDDEN",
    "PROFILE_CEILING_INVALID",
)


@dataclass(frozen=True)
class AnalysisProfile:
    name: str
    stages: tuple[str, ...]
    settings: Mapping[str, Any] = field(default_factory=dict)
    ceiling_credits: Optional[int] = None


@dataclass(frozen=True)
class ProfileVersion:
    name: str
    version: int
    profile_hash: str
    profile: AnalysisProfile


def profile_issues(profile: AnalysisProfile, known_stages: Optional[Iterable[str]] = None) -> list[Issue]:
    """Rule check: a plain name, at least one stage (each known when a registry is given), no field named like a user, key or case field, no variant-like
    value, a positive ceiling."""
    out: list[Issue] = []
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", profile.name):
        out.append(Issue("PROFILE_NAME_INVALID", "$.name", "a profile name is 1 to 64 plain characters"))
    if not profile.stages or len(set(profile.stages)) != len(profile.stages):
        out.append(Issue("PROFILE_STAGES_INVALID", "$.stages", "a profile lists each stage once and at least one stage"))
    if known_stages is not None:
        known = set(known_stages)
        out.extend(Issue("PROFILE_STAGE_UNKNOWN", f"$.stages.{s}", "not a registered stage") for s in profile.stages if s not in known)
    if profile.ceiling_credits is not None and (
        not isinstance(profile.ceiling_credits, int) or isinstance(profile.ceiling_credits, bool) or profile.ceiling_credits <= 0
    ):
        out.append(Issue("PROFILE_CEILING_INVALID", "$.ceiling_credits", "a ceiling is a positive integer"))

    def walk(node: Any, path: str) -> None:
        if isinstance(node, Mapping):
            for key, value in node.items():
                if _FORBIDDEN_NAME.search(str(key)):
                    out.append(Issue("PROFILE_FIELD_FORBIDDEN", f"{path}.{key}", "a profile holds no key, user, account or case field"))
                walk(value, f"{path}.{key}")
        elif isinstance(node, (list, tuple)):
            for index, value in enumerate(node):
                walk(value, f"{path}[{index}]")
        elif isinstance(node, str) and is_canonical_key(node):
            out.append(Issue("PROFILE_VALUE_FORBIDDEN", path, "a profile holds no variant"))

    walk(dict(profile.settings), "$.settings")
    return out


class ProfileRefused(ValueError):
    def __init__(self, issues: list[Issue]) -> None:
        self.issues = issues
        super().__init__("; ".join(i.code for i in issues))


def _content(profile: AnalysisProfile, version: int) -> dict[str, Any]:
    return {
        "name": profile.name,
        "version": version,
        "stages": list(profile.stages),
        "settings": dict(profile.settings),
        "ceiling_credits": profile.ceiling_credits,
    }


class ProfileStore:
    """Append-only store of profile versions."""

    def __init__(self, known_stages: Optional[Iterable[str]] = None) -> None:
        self._known = list(known_stages) if known_stages is not None else None
        self._versions: dict[str, list[ProfileVersion]] = {}

    def save(self, profile: AnalysisProfile) -> ProfileVersion:
        """Save a profile. The same content returns the existing latest version; a change appends a new one. Refuses a profile that breaks a rule."""
        issues = profile_issues(profile, self._known)
        if issues:
            raise ProfileRefused(issues)
        history = self._versions.setdefault(profile.name, [])
        if history and _content(history[-1].profile, history[-1].version) == _content(profile, history[-1].version):
            return history[-1]
        version = len(history) + 1
        saved = ProfileVersion(profile.name, version, doc_digest(_content(profile, version)), profile)
        history.append(saved)
        return saved

    def get(self, name: str, version: Optional[int] = None) -> ProfileVersion:
        history = self._versions[name]
        return history[-1] if version is None else history[version - 1]

    def versions(self, name: str) -> list[int]:
        return [v.version for v in self._versions.get(name, [])]


def request_fields(saved: ProfileVersion) -> dict[str, Any]:
    """The fields a run request takes from a saved profile: its stages, its hash and its ceiling. No settings leave the profile here."""
    return {"profile_hash": saved.profile_hash, "stages": list(saved.profile.stages), "ceiling_credits": saved.profile.ceiling_credits}
