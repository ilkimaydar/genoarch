"""F6d, the local and institution-run profile: the start guard and the egress guard (SX2 section 4, F6d items 1 and 2; task SX2-13, the offline part).

`LocalProfile = { deployment_kind: local_only|institution_hosted, image_digest, network_policy: none|allowlist, bundle }`.

Start guard. A `local_only` profile (network policy `none`) starts only when the container's network namespace holds nothing but loopback and has no
default route; otherwise the start is refused with LOCAL_NETWORK_REACHABLE and its fixed text. The probe is data (`NetworkProbe`): this package never opens a
socket or reads the machine's interfaces, the caller (the container entry point) supplies what it found. An `institution_hosted` profile (network policy
`allowlist`, destinations from the case governance record's `processors_allowed[]`) has a network by design, so the loopback-only rule is not applied to it;
that reading of SX2 section 4 (items 1 and 2 together) is UNVERIFIED, and the spec's fixture exercises `local_only` only.

Egress guard. Offline `egress.send` denies every attempt and logs a hash-chained local row with the guard name, the destination class and the kind; never an
address and never the processor's name. For `institution_hosted` an attempt is allowed only when its processor is in the declared list, and denied
otherwise. Both outcomes are logged.

What is not here: the container image, `--network none` at run time (S02 task T-15, owner decision OD-053; Docker documentation was not read), the SBOM,
the update path and the support boundary (SX2-17). The guards decide; they do not enforce the namespace. Enforcement is the container's job.
"""
import re
from dataclasses import dataclass
from typing import Literal, Optional, Sequence, Tuple

from genoarch_schema import GovernanceRecord
from pydantic import field_validator, model_validator

from ._base import Closed
from .bundle import BundleManifest
from .chain import LocalAuditChain
from .texts import render

DEPLOYMENT_KINDS = ("local_only", "institution_hosted")
LOOPBACK = "lo"
GUARD_NAME = "egress_send"
_DIGEST = re.compile(r"^sha256:[0-9a-f]{64}$")
_CLASS_WORD = re.compile(r"^[a-z][a-z0-9_]{0,31}$")  # destination class and attempt kind are short lower-case words; the vocabulary is UNVERIFIED
_PROCESSOR = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/+\-]{0,63}$")


class NetworkProbe(Closed):
    """What the container entry point found: the names of its network interfaces and whether a default route exists."""

    interfaces: Tuple[str, ...]
    default_route: bool


class LocalProfile(Closed):
    """The profile a local or institution-run deployment starts with. `image_digest` is a `sha256:` pin (a tag is refused)."""

    deployment_kind: Literal["local_only", "institution_hosted"]
    image_digest: str
    network_policy: Literal["none", "allowlist"]
    bundle: Optional[BundleManifest] = None

    @field_validator("image_digest")
    @classmethod
    def _digest(cls, value: str) -> str:
        if not _DIGEST.match(value):
            raise ValueError("the image is named by a sha256: digest, not a tag")
        return value

    @model_validator(mode="after")
    def _policy_matches_kind(self) -> "LocalProfile":
        wanted = "none" if self.deployment_kind == "local_only" else "allowlist"
        if self.network_policy != wanted:
            raise ValueError(f"a {self.deployment_kind} profile has network policy {wanted}")
        return self


@dataclass(frozen=True)
class StartDecision:
    """Whether the container may start; a refusal carries its code and fixed message."""

    start: bool
    code: Optional[str] = None
    message: Optional[str] = None


def start_guard(profile: LocalProfile, probe: NetworkProbe, chain: Optional[LocalAuditChain] = None) -> StartDecision:
    """Refuse a `local_only` start unless only loopback exists and there is no default route. One `local.start` row is logged when a chain is given
    (code on a refusal, `network=none` or `network=allowlist` on a start)."""
    if profile.network_policy == "none":
        reachable = bool([name for name in probe.interfaces if name != LOOPBACK] or probe.default_route)
        if reachable:
            if chain is not None:
                chain.append("local.start", "denied", code="LOCAL_NETWORK_REACHABLE")
            return StartDecision(False, "LOCAL_NETWORK_REACHABLE", render("LOCAL_NETWORK_REACHABLE"))
    if chain is not None:
        chain.append("local.start", "allowed", network=profile.network_policy)
    return StartDecision(True)


class EgressGuard:
    """The offline `egress.send` guard. Every attempt is logged to the local chain; `attempt` returns True only for a declared processor of an
    `institution_hosted` profile."""

    def __init__(self, profile: LocalProfile, chain: LocalAuditChain, processors_allowed: Sequence[str] = ()) -> None:
        if profile.deployment_kind == "local_only" and processors_allowed:
            raise ValueError("a local_only profile declares no processors")
        for processor in processors_allowed:
            if not _PROCESSOR.match(processor):
                raise ValueError("a processor is a plain id")
        self._kind = profile.deployment_kind
        self._allowed = frozenset(processors_allowed)
        self._chain = chain

    @classmethod
    def from_governance(cls, profile: LocalProfile, chain: LocalAuditChain, record: GovernanceRecord) -> "EgressGuard":
        """Take the declared processors from the case governance record (`processors_allowed[]`, SX2 section 4). The record's deployment kind must be the
        profile's, so a hosted record cannot widen a local-only profile."""
        if record.deployment_kind != profile.deployment_kind:
            raise ValueError("the governance record and the profile name different deployment kinds")
        return cls(profile, chain, tuple(record.processors_allowed))

    def attempt(self, *, dest_class: str, kind: str, processor: Optional[str] = None) -> bool:
        """Decide and log one outbound attempt. The row holds the guard name, `dest_class` and `kind` only."""
        if not _CLASS_WORD.match(dest_class) or not _CLASS_WORD.match(kind):
            raise ValueError("destination class and kind are short lower-case words")
        allowed = self._kind == "institution_hosted" and processor is not None and processor in self._allowed
        self._chain.append("egress.attempt", "allowed" if allowed else "denied", guard=GUARD_NAME, dest_class=dest_class, kind=kind)
        return allowed
