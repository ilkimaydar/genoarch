"""SB2-14 (labelled wrapper over the R12 tiering engine), SB2-15 (confirm gate, version-drift notice) under SB2-D6 and SB2-D7 (DEFAULT_ASSUMED).

R12 built the engine (`genoarch_annotate.run_3c`: modes, MOI hint, coverage listing, `min_entry_class`, suggestions). Nothing here re-implements a tier.
This module adds:

* `run_tiering`: the engine called with the settings objects of the two decisions, with their stamps in the output. SB2-D7's default floor is `high`;
`moderate` or `low` change
  the counts (tested). The tiers P1 to P3 are not ACMG classes and no probability is emitted.
* The confirm gate of SB2-D6: `suggest_panels` shows the ranked suggestions (rule `overlap_top4_v0`, `needs_confirmation`), `confirm_panels` turns the
researcher's explicit choice
  into the `use` list, and a suggestion is never used by itself. Tier mode is the default; restrict mode also needs `confirmed=True`, set by a person.
* `version_drift` and `retier` (SB2 section 7: a changed panel version never silently re-tiers an old run): the earlier run's panel stamps are compared
with the current
  snapshots by version and content digest; a drift is reported in a notice, the earlier tiers are left alone, and a new run happens only when the caller
  accepts the drift.
  The wording of the notice is this package's own (UNVERIFIED: SB2 gives no text for it).
"""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional, Sequence

from genoarch_annotate.panels3c import PanelInputError, run_3c

from .decisions import PanelSelectionPolicy, TierRulePolicy, stamps

DRIFT_KINDS = ("version_changed", "content_changed", "panel_missing")  # names are this package's own (UNVERIFIED)


def run_tiering(
    snapshots: Sequence[Mapping[str, Any]],
    genes: Sequence[Mapping[str, Any]],
    case: Mapping[str, Any],
    *,
    use: Sequence[str],
    run_utc: str,
    rule: Optional[TierRulePolicy] = None,
    selection: Optional[PanelSelectionPolicy] = None,
    confirmed: bool = False,
    as_of: Optional[str] = None,
    open_only: bool = False,
) -> Dict[str, Any]:
    """The R12 engine with the decision settings. `confirmed` is the explicit confirmation of restrict mode: it has no default of True here."""
    rule, selection = rule or TierRulePolicy(), selection or PanelSelectionPolicy()
    out = run_3c(
        list(snapshots),
        list(genes),
        case,
        use=list(use),
        run_utc=run_utc,
        mode=selection.mode,
        min_entry_class=rule.min_entry_class,
        as_of=as_of,
        open_only=open_only,
        confirmed=confirmed,
    )
    out["default_assumed"] = stamps(rule, selection)
    return out


def suggest_panels(
    snapshots: Sequence[Mapping[str, Any]],
    genes: Sequence[Mapping[str, Any]],
    case: Mapping[str, Any],
    *,
    run_utc: str,
    as_of: Optional[str] = None,
    open_only: bool = False,
) -> Optional[Dict[str, Any]]:
    """Ranked panel suggestions from the case's S01 genes, or None when the case has none. No panel is used and no tier is made."""
    out = run_3c(list(snapshots), list(genes), case, use=[], run_utc=run_utc, as_of=as_of, open_only=open_only)
    return out.get("suggestions")


def confirm_panels(
    snapshots: Sequence[Mapping[str, Any]], suggestions: Optional[Mapping[str, Any]], chosen: Sequence[str]
) -> Dict[str, Any]:
    """The researcher's explicit choice as a `use` list. A panel that is not among the snapshots is refused, and the error names the code only (VER11-027);
    nothing is chosen on the researcher's behalf (SB2-D6)."""
    available = {s["panel_id"] for s in snapshots}
    suggested = {row["panel_id"] for row in (suggestions or {}).get("rows", [])}
    use: List[str] = []
    for panel_id in chosen:
        if panel_id not in available:
            raise PanelInputError("panel_not_in_snapshots", "chosen")  # the typed id is not echoed (VER11-027)
        if panel_id not in use:
            use.append(panel_id)
    return {
        "use": use,
        "from_suggestion": sorted(set(use) & suggested),
        "named_by_researcher": sorted(set(use) - suggested),
        "needs_confirmation": bool(suggested) and not use,
    }


def run_with_confirmation(
    snapshots: Sequence[Mapping[str, Any]],
    genes: Sequence[Mapping[str, Any]],
    case: Mapping[str, Any],
    *,
    chosen: Sequence[str],
    run_utc: str,
    rule: Optional[TierRulePolicy] = None,
    selection: Optional[PanelSelectionPolicy] = None,
    confirmed: bool = False,
    as_of: Optional[str] = None,
    open_only: bool = False,
) -> Dict[str, Any]:
    """Suggest, require the researcher's choice, then tier. With nothing chosen the result is the engine's PANEL_NOT_CHOSEN abstention plus the
    suggestions."""
    suggestions = suggest_panels(snapshots, genes, case, run_utc=run_utc, as_of=as_of, open_only=open_only)
    confirmation = confirm_panels(snapshots, suggestions, chosen)
    out = run_tiering(
        snapshots, genes, case, use=confirmation["use"], run_utc=run_utc, rule=rule, selection=selection, confirmed=confirmed, as_of=as_of, open_only=open_only
    )
    out["confirmation"] = confirmation
    return out


def version_drift(previous: Mapping[str, Any], snapshots: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    """Compare the panels that an earlier 3c run used with the snapshots now. Reports each drift and leaves the earlier run untouched."""
    current = {s["panel_id"]: s for s in snapshots}
    drifted: List[Dict[str, Any]] = []
    unchanged = 0
    for stamp in previous.get("panel_stamp", []):
        panel_id, was_version, was_digest = stamp.get("panel_id"), stamp.get("source_version"), stamp.get("content_sha256")
        now = current.get(panel_id)
        if now is None:
            kind, now_version, now_digest = "panel_missing", None, None
        else:
            now_version, now_digest = now.get("source_version"), now.get("content_sha256")
            # type: ignore[assignment]
            kind = "version_changed" if now_version != was_version else ("content_changed" if now_digest != was_digest else None)
        if kind is None:
            unchanged += 1
            continue
        drifted.append(
            {"panel_id": panel_id, "kind": kind, "was_version": was_version, "now_version": now_version, "was_digest": was_digest, "now_digest": now_digest}
        )
    drifted.sort(key=lambda row: row["panel_id"])
    notice = None
    if drifted:
        first = drifted[0]
        notice = (
            "%d panel(s) changed since this run was made (first: %s, %s). The earlier tiers were left as they were. "
            "Making new tiers against the changed panels needs your confirmation." % (len(drifted), first["panel_id"], first["kind"].replace("_", " "))
        )
    return {"drifted": drifted, "unchanged": unchanged, "notice": notice, "earlier_tiers_changed": False}


def retier(
    previous: Mapping[str, Any],
    snapshots: Sequence[Mapping[str, Any]],
    genes: Sequence[Mapping[str, Any]],
    case: Mapping[str, Any],
    *,
    run_utc: str,
    accept_drift: bool = False,
    rule: Optional[TierRulePolicy] = None,
    selection: Optional[PanelSelectionPolicy] = None,
    confirmed: bool = False,
) -> Dict[str, Any]:
    """A re-run of an earlier run's panels. Without drift it simply runs again. With drift and no acceptance nothing is re-tiered and the notice is the
    answer."""
    drift = version_drift(previous, snapshots)
    if drift["drifted"] and not accept_drift:
        return {
            "retiered": False,
            "drift": drift,
            "previous_counts": dict(previous.get("counts", {})),
            "default_assumed": stamps(rule or TierRulePolicy(), selection or PanelSelectionPolicy()),
        }
    use = list(previous.get("parameters", {}).get("use", []))
    present = {s["panel_id"] for s in snapshots}
    out = run_tiering(
        snapshots,
        genes,
        case,
        use=[p for p in use if p in present],
        run_utc=run_utc,
        rule=rule,
        selection=selection,
        confirmed=confirmed,
        as_of=previous.get("parameters", {}).get("as_of"),
    )
    return {"retiered": True, "drift": drift, "result": out, "default_assumed": out["default_assumed"]}
