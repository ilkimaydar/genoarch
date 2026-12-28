"""SB4-18 leftover: the VA-Spec-shaped sidecar of accepted evidence items, and the seqr and Scout export stubs (decision SB4:D8).

Shape only. The VA-Spec and VRS documents, the seqr and Scout import formats and their licences were not read (UNVERIFIED), so the field names below are this
build's pick, `vrs_id` is always `null` (computing a VRS id needs a sequence repository of several gigabytes, which this package never downloads), and no
conformance to any format is claimed. The sidecar carries items a person accepted and the hand-off from `review.s04_items`; it holds no score file.

Decision SB4:D8. Default `va_spec_sidecar_only`: the sidecar is built and the two export targets refuse with `EXPORT_FORMAT_NOT_READ`. Option
`sidecar_and_export_stubs`: the targets return a stub that lists item identifiers and statement digests only; a stub is not a file of that format.
"""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from genoarch_schema import sha256_hex

from .settings import DEFAULT_SETTINGS, ExtSettings
from .wording import RUO_NOTICE, abstention

D8 = "SB4:D8"
SHAPE = "va_spec_like_v0"  # this build's name for the shape (UNVERIFIED)
TARGETS = ("seqr", "scout")


def build_sidecar(hand_off: Mapping[str, Any], *, as_of: str, settings: ExtSettings = DEFAULT_SETTINGS) -> dict[str, Any]:
    """The sidecar of the items in `hand_off["items"]` (the output of `review.s04_items`). An empty hand-off gives no statement and an abstention."""
    statements = []
    for item in sorted(hand_off.get("items", ()), key=lambda i: (i["variant"], i["code"], i["item_id"])):
        body = {
            "item_id": item["item_id"],
            "variant": item["variant"],
            "vrs_id": None,
            "vrs_id_reason": "no_sequence_repository",
            "code": item["code"],
            "strength": item["strength"],
            "citation": item["citation"],
            "evidence_date": item["as_of"],
            "asserted_by_ref": item["asserted_by_ref"],
        }
        statements.append(dict(body, statement_digest=sha256_hex(body)))
    problems = [] if statements else [abstention("NO_ACCEPTED_ITEMS", ["accept_an_item"], as_of=as_of)]
    return {
        "shape": SHAPE,
        "shape_notice": abstention("SIDECAR_SHAPE_ONLY", [])["message"],
        "as_of": as_of,
        "statements": statements,
        "score_files": [],
        "abstentions": problems,
        "decisions": settings.stamps(D8),
        "notice": RUO_NOTICE,
    }


def export_stub(sidecar: Mapping[str, Any], target: str, settings: ExtSettings = DEFAULT_SETTINGS) -> dict[str, Any]:
    """The export for one target. Under the default it is refused; under `sidecar_and_export_stubs` it is a stub of identifiers and digests."""
    name = target if target in TARGETS else "unlisted"
    out: dict[str, Any] = {"target": name, "decisions": settings.stamps(D8), "notice": RUO_NOTICE}
    if name == "unlisted" or settings.value(D8) != "sidecar_and_export_stubs":
        out.update(kind="refused", abstention=abstention("EXPORT_FORMAT_NOT_READ", ["owner_reads_format"], target=name), items=[])
        return out
    out.update(
        kind="stub",
        abstention=None,
        stub_notice=abstention("EXPORT_STUB_ONLY", [], target=name)["message"],
        items=[{"item_id": s["item_id"], "statement_digest": s["statement_digest"]} for s in sidecar["statements"]],
    )
    return out


def export_all(sidecar: Mapping[str, Any], settings: ExtSettings = DEFAULT_SETTINGS) -> Sequence[dict[str, Any]]:
    """`export_stub` for every target, in the order of `TARGETS`."""
    return [export_stub(sidecar, t, settings) for t in TARGETS]
