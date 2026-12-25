"""The permission matrix of SL08 section 2.3 as data, and one function that reads it.

Columns are F2 flag bundles on one case (SL06 holds the workspace roles). A cell is `Y`, `-`, `meta` (workspace or case metadata only, no content),
`Y1` (footnote 1: not on a version where the actor recorded a decision, unless the policy sets `single_reader_ok`) or `Y2` (footnote 2: needs a live
attestation and a per-case action token). The footnote tests are made by the caller that owns the facts; this module only says which cells need them.
An SL06 `admin` reads no case content without a case flag (SL08 2.3 footnote 2, "my reading"), so no `admin` role exists here.
"""

from __future__ import annotations

from .vocab import ROLES

__all__ = ["MATRIX", "ACTIONS", "cell", "allowed", "metadata_only", "needs_footnote"]

_ORDER = ROLES  # owner, analyst, reviewer, commenter, reader, auditor


def _row(*cells: str) -> dict[str, str]:
    return dict(zip(_ORDER, cells))


# One row per row of the table in SL08 2.3, in the table's order.
MATRIX: dict[str, dict[str, str]] = {
    "view_version": _row("Y", "Y", "Y", "Y", "Y", "meta"),
    "notes_read_write": _row("Y", "Y", "Y", "Y", "-", "-"),
    "decisions_edit_submit_recall": _row("Y", "Y", "-", "-", "-", "-"),
    "second_read_endorse": _row("-", "-", "Y1", "-", "-", "-"),
    "lock_reopen_withdraw": _row("Y", "-", "-", "-", "-", "-"),
    "share_grant_revoke": _row("Y", "-", "-", "-", "-", "-"),
    "local_exports": _row("Y", "Y", "Y", "-", "-", "-"),
    "external_export_prepare": _row("Y2", "-", "-", "-", "-", "-"),
    "match_import_triage_panels": _row("Y", "Y", "-", "-", "-", "-"),
    "case_timeline": _row("Y", "Y", "Y", "-", "-", "meta"),
    "workspace_audit_views": _row("-", "-", "-", "-", "-", "Y"),
    "delete_case": _row("Y", "-", "-", "-", "-", "-"),
}
ACTIONS = tuple(MATRIX)


def cell(action: str, role: str) -> str:
    """The cell of the matrix; an unknown action or role is a `KeyError` with fixed text (it does not repeat the value), never a silent allow."""
    try:
        return MATRIX[action][role]
    except KeyError:
        raise KeyError("unknown action or role") from None


def allowed(action: str, role: str, *, footnote_ok: bool = False) -> bool:
    """True when the role may do the action with content. `Y1` and `Y2` need `footnote_ok=True`, which the caller sets only after the footnote test."""
    value = cell(action, role)
    if value == "Y":
        return True
    if value in ("Y1", "Y2"):
        return bool(footnote_ok)
    return False


def metadata_only(action: str, role: str) -> bool:
    """True for a `meta` cell: the role sees ids, hashes and states but no content."""
    return cell(action, role) == "meta"


def needs_footnote(action: str, role: str) -> int | None:
    """1 or 2 when the cell carries a footnote, otherwise None."""
    value = cell(action, role)
    return int(value[1]) if value in ("Y1", "Y2") else None
